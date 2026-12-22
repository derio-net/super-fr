<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-scaffold-config-target--scaffold-config-target

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T12:57:33+00:00 -->
### repro-1 · repro · Under quiet, fr init scaffold exits 0 for a declaration fr ignores

Disposable quiet repo with a fetched fr-config: `fr init scaffold --profile admin ...` prints `scaffolded:`, writes `.devcontainer/fr-profiles.yaml`, and the same process says that file is ignored. Pinned by `tests/unit/test_scaffold_config_target.py` (7 of 8 fail before the fix; the `repo` case passes).

<!-- fr:journal kind=ruled-out scope=debug id=ruled-1 created=2026-12-22T12:57:51+00:00 -->
### ruled-1 · ruled-out · Not the reader: located() is right to ignore the old path

`fr.config.space._locate` ignores the product's old file while the configuration branch is fetched (R4), so a feature branch cannot shadow reviewed configuration. Reading it would remove the review boundary.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T12:58:09+00:00 -->
### cause-1 · root-cause · profiles_target falls back to the ignored product file when the local configuration checkout lacks profiles.yaml

`profiles_target` refuses under quiet and stealth only when `path.exists()` in the LOCAL configuration checkout; otherwise it returns the old product path. That is wrong because no reader takes that path once the configuration branch is fetched. The test is on the local checkout, not on the placement, so scaffold also bypasses the refusal when the branch HOLDS the file and this host has no fr-config worktree yet (the file-present cases). Stealth has the same hole in `scaffold_profile`, masked at the CLI by `refuse_repo_config`.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T13:07:22+00:00 state=open -->
### fix-1 · finding [open] · scaffold refuses before any write wherever declarations live on a configuration branch

`_refuse_configuration_branch` runs at the top of `scaffold_profile`, decided by the
placement (`config_space(...).ref`), not by whether a local checkout holds the file. It
names the branch and path, prints the entry to add by pull request and how to create a
missing file. The product fallback in `profiles_target` and the quiet branch of
`_commit_profile` are gone (unreachable). Failing test first:
`tests/unit/test_scaffold_config_target.py`, 7 of 8 red before, all green after, covering
quiet with the file missing and present, stealth, and `repo`.

<!-- fr:journal kind=finding scope=debug id=fix-1-resolved created=2026-12-22T13:07:22+00:00 state=fixed resolves=fix-1 -->
### fix-1-resolved · finding [fixed] · resolves fix-1: scaffold refuses before any write wherever declarations live on a configuration branch

The refusal and its tests are committed on the branch; 499 tests over scaffold, placement, configuration and the mirrors pass.

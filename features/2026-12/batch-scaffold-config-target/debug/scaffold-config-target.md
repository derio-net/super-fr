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

<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-scaffold-config-target--scaffold-config-target

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T12:57:33+00:00 -->
### repro-1 · repro · Under quiet, fr init scaffold exits 0 for a declaration fr ignores

Disposable quiet repo with a fetched fr-config: `fr init scaffold --profile admin ...` prints `scaffolded:`, writes `.devcontainer/fr-profiles.yaml`, and the same process says that file is ignored. Pinned by `tests/unit/test_scaffold_config_target.py` (7 of 8 fail before the fix; the `repo` case passes).

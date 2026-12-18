<!-- fr:journal-schema=6 -->
# Journal: 2026-12-gate-release-advice--gate-release-advice

<!-- fr:journal kind=repro scope=debug id=advice-repro created=2026-12-18T09:15:12+00:00 -->
### advice-repro · repro · Last gate passed but release advice could not identify train mode

Operator report: after a successful last gate in a quiet repo with queue.release: train on origin/fr-config, advice reported KeyError: triage is not repo configuration. Reproduce in a temporary checkout by calling target_release_mode with a matching origin and a fetched configuration branch, without passing another gate.

<!-- fr:journal kind=hypothesis scope=debug id=config-space created=2026-12-18T09:20:35+00:00 -->
### config-space · hypothesis · Check whether triage is a configuration-space file rather than an artifact kind

The existing fixture replaced located with a path, bypassing its kind lookup. Compare the wave driver read and exercise real fetched refs with a conflicting product file.

<!-- fr:journal kind=root-cause scope=debug id=wrong-reader created=2026-12-18T09:20:51+00:00 -->
### wrong-reader · root-cause · The last-gate reader passed a file key to the legacy kind resolver

located calls config_kind_path, which rejects triage before any YAML is read. The exception became ModeUnknown even when the configuration was valid. ConfigSpace.at_default resolves the triage key at the appropriate fetched ref, without a quiet worktree.

<!-- fr:journal kind=finding scope=debug id=release-advice created=2026-12-18T09:21:50+00:00 state=fixed -->
### release-advice · finding [fixed] · Read the release mode from the repo's configuration ref

Replaced the legacy kind lookup with ConfigSpace.at_default. A missing file on a known ref uses workflow advice; missing refs, invalid config and an unrelated checkout stay unknown. The previous path mock hid the failure. A fake-forge last pass now reads a real quiet config ref without a worktree and rejects workflow advice for train. Repo and stealth fixtures cover the other placements. The gate, reason-safety and config tripwire tests passed (87 tests).

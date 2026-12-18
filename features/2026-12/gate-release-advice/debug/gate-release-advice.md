<!-- fr:journal-schema=6 -->
# Journal: 2026-12-gate-release-advice--gate-release-advice

<!-- fr:journal kind=repro scope=debug id=advice-repro created=2026-12-18T09:15:12+00:00 -->
### advice-repro · repro · Last gate passed but release advice could not identify train mode

Operator report: after a successful last gate in a quiet repo with queue.release: train on origin/fr-config, advice reported KeyError: triage is not repo configuration. Reproduce in a temporary checkout by calling target_release_mode with a matching origin and a fetched configuration branch, without passing another gate.

<!-- fr:journal kind=hypothesis scope=debug id=config-space created=2026-12-18T09:20:35+00:00 -->
### config-space · hypothesis · Check whether triage is a configuration-space file rather than an artifact kind

The existing fixture replaced located with a path, bypassing its kind lookup. Compare the wave driver read and exercise real fetched refs with a conflicting product file.

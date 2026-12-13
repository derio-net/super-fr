<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-fold-git-processes

<!-- fr:journal kind=repro scope=debug id=repro-fold created=2026-12-13T08:35:46+00:00 -->
### repro-fold · repro · fr acceptance status under quiet starts 11,235 git processes

615 merged features on origin/fr. `fr acceptance status --brief` 397 s, 385 s of it git (measured in #2024, fr 9.2.5). Reproduced by dumping `fr.acceptance.fold.effective` twice in one process from the unchanged source, counting `subprocess.run`.

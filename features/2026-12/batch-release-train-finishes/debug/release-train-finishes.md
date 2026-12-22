<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-train-finishes--release-train-finishes

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T20:00:36+00:00 -->
### repro-1 · repro · On v11.1.0 a tagged candidate never gets its final, and the drive exits with its release in CI

Synthetic: `tests/integration/test_owed_release.py` (real release program, private remote) prints `is tagged: nothing to release` on a tip tagged v4.24.0-rc.1 with no gate waiting. `tests/unit/test_release_train_drive.py` (real paced loop and queue executor) prints `built slot-1 release` then `pending 0, closing 0` and exits 0. Both committed red in 73dbdda490, before the fix.

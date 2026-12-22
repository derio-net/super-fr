<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-killed-suite-evidence--batch-killed-suite-evidence

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T22:30:08+00:00 -->
### repro-1 · repro · A killed suite reads as exit 0 on v11.1.0

Synthetic pytest project (40 half-second tests), agent text identical to v11.1.0. (A) `timeout 4 pytest -n 2 > L 2>&1; echo exit=$? >> L`: status 0. (B) the documented `(cmd; echo exit=$?) > log 2>&1 &` with a killed cmd: status 0. (C) the documented `kill $(cat log.pid)`: the wrapper dies, no exit= line is ever written, and pytest keeps running and writing. In all three pytest prints nothing about being killed. Not reproduced: the loss of the exit= line by xdist workers overwriting it, which the issue marks as inferred.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T22:30:21+00:00 -->
### cause-1 · root-cause · Nothing that outlives the suite records how it ended

The documented long-command form ends in echo, so the wrapper's own status is echo's, and its only record is a line in the log the suite's processes share. log.pid names the wrapper, not the suite, so the documented kill removes the one process that would record the end and leaves the suite running. The pytest session has no SIGTERM handler, so it is silent as well.

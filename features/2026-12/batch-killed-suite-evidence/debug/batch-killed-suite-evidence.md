<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-killed-suite-evidence--batch-killed-suite-evidence

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T22:30:08+00:00 -->
### repro-1 · repro · A killed suite reads as exit 0 on v11.1.0

Synthetic pytest project (40 half-second tests), agent text identical to v11.1.0. (A) `timeout 4 pytest -n 2 > L 2>&1; echo exit=$? >> L`: status 0. (B) the documented `(cmd; echo exit=$?) > log 2>&1 &` with a killed cmd: status 0. (C) the documented `kill $(cat log.pid)`: the wrapper dies, no exit= line is ever written, and pytest keeps running and writing. In all three pytest prints nothing about being killed. Not reproduced: the loss of the exit= line by xdist workers overwriting it, which the issue marks as inferred.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T22:30:21+00:00 -->
### cause-1 · root-cause · Nothing that outlives the suite records how it ended

The documented long-command form ends in echo, so the wrapper's own status is echo's, and its only record is a line in the log the suite's processes share. log.pid names the wrapper, not the suite, so the documented kill removes the one process that would record the end and leaves the suite running. The pytest session has no SIGTERM handler, so it is silent as well.

<!-- fr:journal kind=discovery scope=debug id=gate-1 created=2026-12-22T22:45:52+00:00 -->
### gate-1 · discovery · The evidence gate read the log of a cut-off run

read_suite_log refused exit=N only for schema 2 runs and never noticed a run that was killed, cut off or had lost a worker, so a log whose command ended 0 passed. t150 confirmed this belongs to the fix and that agents version 13 is free.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-1 created=2026-12-22T22:45:52+00:00 -->
### ruled-1 · ruled-out · Stopping the suite with pkill -P on the wrapper's pid

Works in bash, zsh and sh, but in omp's own shell a backgrounded subshell is no real process (its pid was 1073742012): pkill found nothing, and kill on it reported success while the suite ran on. The detached form now writes the suite's own pid. Checked with real pytest under uv in omp's shell, and with a plain command in bash, zsh and sh.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T22:45:52+00:00 state=fixed review_scope=in -->
### fix-1 · finding [fixed] (reviewer: in scope) · A killed suite keeps its status, records its end and is refused as evidence

long_commands.py and fr-phase-executor.md (agents 12 -> 13, all mirrors) document a form that ends with the suite's status and records it in log.exit; tests/killed_session.py prints a last line when a signal ends the session; fr/run/evidence/suite_end.py refuses a log with a non-zero exit, a killed line, a dead xdist worker, or pytest progress without a summary. Pinned by tests/unit/test_killed_suite.py, written first and red.

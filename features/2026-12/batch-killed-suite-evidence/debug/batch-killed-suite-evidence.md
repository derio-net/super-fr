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

<!-- fr:journal kind=discovery scope=debug id=review-1 created=2026-12-22T22:55:41+00:00 -->
### review-1 · discovery · First independent review of the #1942 fix: seven findings, kept as rev1-1 to rev1-7

The command forms, the killed line and the mirrors held up under bash, zsh, sh, dash and omp's shell. The evidence gate did not yet: rev1-1 to rev1-6 in scope, rev1-7 older than this change (the reviewer agent KilledSuiteReview returned them as d-r1 to d-r7; its dispatch was closed because the fixes changed the reviewed code).

<!-- fr:journal kind=finding scope=debug id=rev1-1 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-1 · finding [open] (reviewer: in scope) · A killed pytest -q log holding only dots is accepted

suite_end.py recognised quiet progress only by its percentage, which is printed when a line is full.

<!-- fr:journal kind=finding scope=debug id=rev1-2 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-2 · finding [open] (reviewer: in scope) · A run ended by SIGINT is accepted

pytest prints a KeyboardInterrupt banner and then a normal summary.

<!-- fr:journal kind=finding scope=debug id=rev1-3 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-3 · finding [open] (reviewer: in scope) · An earlier summary hides a later run that was cut off

The summary was accepted anywhere in the log.

<!-- fr:journal kind=finding scope=debug id=rev1-4 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-4 · finding [open] (reviewer: in scope) · Colour codes break the log marks in both directions

A finished coloured xdist log was refused and a killed coloured one accepted.

<!-- fr:journal kind=finding scope=debug id=rev1-5 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-5 · finding [open] (reviewer: in scope) · A failed return cannot name the log of a failed suite

The new form ends with the suite's status, and the writer check counts only commands that exited 0.

<!-- fr:journal kind=finding scope=debug id=rev1-6 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-6 · finding [open] (reviewer: in scope) · A finished -qq log is refused with advice that cannot work

Running the suite again gives the same log.

<!-- fr:journal kind=finding scope=debug id=rev1-7 created=2026-12-22T22:55:41+00:00 state=open review_scope=out -->
### rev1-7 · finding [open] (reviewer: out of scope) · A final summary that reports failures is accepted

Older than this change; same function.

<!-- fr:journal kind=finding scope=debug id=exec-leak created=2026-12-22T22:55:41+00:00 state=open review_scope=out -->
### exec-leak · finding [open] (reviewer: out of scope) · Ending `fr isolation exec` leaves its command running in the container

In devcontainer mode, a SIGTERM to `fr isolation exec -- sleep 25` ended the host side with 143, and `pgrep` inside the container still showed the sleep. So stopping a suite started through the exec bridge records the right status but leaves the suite running and using the container's memory. Seen on v11.1.1 source while checking super-fr#1942; not caused by that fix.

<!-- fr:journal kind=finding scope=debug id=rev1-1-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-1 -->
### rev1-1-resolved · finding [fixed] · resolves rev1-1: A killed pytest -q log holding only dots is accepted

A log that stops at a line of dots counts as progress. Pinned by the dots-only case of tests/unit/test_killed_suite.py.

<!-- fr:journal kind=finding scope=debug id=rev1-2-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-2 -->
### rev1-2-resolved · finding [fixed] · resolves rev1-2: A run ended by SIGINT is accepted

pytest's interruption banner is refused. Pinned by the interrupted case.

<!-- fr:journal kind=finding scope=debug id=rev1-3-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-3 -->
### rev1-3-resolved · finding [fixed] · resolves rev1-3: An earlier summary hides a later run that was cut off

Progress after the last summary needs a summary of its own. Pinned by cut-off-after-a-finished-run and, for two finished runs, two-runs.

<!-- fr:journal kind=finding scope=debug id=rev1-4-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-4 -->
### rev1-4-resolved · finding [fixed] · resolves rev1-4: Colour codes break the log marks in both directions

Colour codes are stripped before the log is read. Pinned by the coloured case in both tests.

<!-- fr:journal kind=finding scope=debug id=rev1-5-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-5 -->
### rev1-5-resolved · finding [fixed] · resolves rev1-5: A failed return cannot name the log of a failed suite

For a return that is not done a missing writer is a warning, since such a return vouches for no code; the session readers stay strict and an unknown holder is still refused. Pinned by test_a_failed_return_may_name_the_log_of_a_failed_suite.

<!-- fr:journal kind=finding scope=debug id=rev1-6-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-6 -->
### rev1-6-resolved · finding [fixed] · resolves rev1-6: A finished -qq log is refused with advice that cannot work

The refusal says that a finished -qq run prints no summary and names both remedies.

<!-- fr:journal kind=finding scope=debug id=rev1-7-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-7 -->
### rev1-7-resolved · finding [fixed] · resolves rev1-7: A final summary that reports failures is accepted

Fixed here, being the same function: a last summary that counts failed or error is refused. Pinned by failed-summary; xfailed still passes (two-runs).

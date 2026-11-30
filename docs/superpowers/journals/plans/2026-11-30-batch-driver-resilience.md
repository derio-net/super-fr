<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-resilience

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a new pure module and a fragment; nothing existing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

functions added to the new module; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

one function added beside current_identity; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the old _installed_version helper and its importlib.metadata import were removed in the same change; nothing further

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

one error class, one walker and one early return in classify; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

one branch in the loop boundary; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · the newer-state R3 restart line and its _run_driver exec path have no test (phase 1)

the newer-state R3 restart line and its _run_driver exec path have no test

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · _post_merge reads installed_code (child process + fingerprint, up to 30s) even when start_code is None (phase 1)

_post_merge reads installed_code (child process + fingerprint, up to 30s) even when start_code is None

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · newer_schema walks any .original attribute without an isinstance(BaseException) check (phase 1)

newer_schema walks any .original attribute without an isinstance(BaseException) check

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · classify's newer-schema refusal drops said/FAIL_MESSAGE, so a fail_exit-wrapped error prints twice (phase 1)

classify's newer-schema refusal drops said/FAIL_MESSAGE, so a fail_exit-wrapped error prints twice

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · the paced rate-limit branch can read a ForgeReadError wrapping NewerStateSchema as a rate limit and retry (R5) (phase 1)

the paced rate-limit branch can read a ForgeReadError wrapping NewerStateSchema as a rate limit and retry (R5)

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · running() at _run_driver start is unguarded; an OSError while fingerprinting crashes the driver (phase 1)

running() at _run_driver start is unguarded; an OSError while fingerprinting crashes the driver

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · _ledger_failure records DriverRefusal, not NewerStateSchema, as the exception class (phase 1)

_ledger_failure records DriverRefusal, not NewerStateSchema, as the exception class

<!-- fr:journal kind=review scope=plan id=review-p1-1 created=2026-11-30T21:08:49+00:00 phase=1 -->
### review-p1-1 · review · phase 1 code review: 7 minor findings, all in scope, all fixed (phase 1)

Independent reviewer over 5035286e..bf4a78b (packages, tests, .changes): R1-R6 implemented as specified; no critical or important issues; seven minor robustness/coverage findings p1-r1..p1-r7, each verified against the code and fixed with a regression test.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: the newer-state R3 restart line and its _run_driver exec path have no test (phase 1)

tests/unit/test_triage_batch_drive_restart.py::test_a_newer_state_restart_says_so_and_execs_once drives the CLI with a pass whose collect raises NewerStateSchema (wrapped in ForgeReadError) and a newer installed identity: one exec, R3's newer-state line.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: _post_merge reads installed_code (child process + fingerprint, up to 30s) even when start_code is None (phase 1)

wave_driver_recovery._post_merge reads the port only when start_code is set; test_a_driver_without_start_code_never_restarts now asserts the port is never called.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: newer_schema walks any .original attribute without an isinstance(BaseException) check (phase 1)

drive_errors.newer_schema walks an `original` only when it is a BaseException; test_the_walk_skips_an_original_that_is_no_exception.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: classify's newer-schema refusal drops said/FAIL_MESSAGE, so a fail_exit-wrapped error prints twice (phase 1)

classify sets said when exc carries FAIL_MESSAGE or said; test_a_fail_exit_wrapping_it_is_already_said (and a ForgeReadError wrap stays unsaid).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: the paced rate-limit branch can read a ForgeReadError wrapping NewerStateSchema as a rate limit and retry (R5) (phase 1)

_loop skips the rate-limit branch when newer_schema(exc) is set; test_a_newer_state_forge_read_is_no_rate_limit_even_with_the_budget_gone (one pass, no wait, exit 2).

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: running() at _run_driver start is unguarded; an OSError while fingerprinting crashes the driver (phase 1)

_run_driver catches OSError, warns once, leaves start_code None; test_an_unfingerprintable_start_runs_on_without_restarting (no traceback, no exec, refusal exit 2).

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: _ledger_failure records DriverRefusal, not NewerStateSchema, as the exception class (phase 1)

_ledger_failure reads failure.original for both kinds; test_the_ledger_records_the_newer_schema_class.

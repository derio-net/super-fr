<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-herdr-restart-truth

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-30T20:58:13+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · the fixtures are hand-trimmed live captures; the negative cases (a finished panel, the shell in front after /exit) decide whether the change is safe

<!-- fr:journal kind=discovery scope=plan id=hrt-p1-no-shell-variant created=2026-11-30T21:38:41+00:00 phase=1 -->
### hrt-p1-no-shell-variant · discovery · no capture shows the manage hint without a shell segment (phase 1)

The no-shell case is derived in the test from screen-manage.json (ANSI stripped, `1 shell · ` removed, panel cut). The README says so. The board case sits in tests/unit/test_session_activity.py, where session_background is tested.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T21:38:41+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

fixtures and a README only, no code to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-30T21:38:41+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the exit-state and restart branches were written in their final shape alongside T4's tidy-up

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T21:38:41+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

docs only, no code to clean

<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-test-flakes

<!-- fr:journal kind=discovery scope=plan id=p1-d1 created=2026-12-02T05:58:25+00:00 phase=1 -->
### p1-d1 · discovery · relative-PATH bash test passes on this host (phase 1)

test_a_relative_path_entry_holding_a_git_is_never_run passes here because bash shares git's directory; the failure mode (FileNotFoundError from a PATH without bash) was shown with a throwaway script, then the test was changed to run bash by absolute path.

<!-- fr:journal kind=discovery scope=plan id=p1-d2 created=2026-12-02T05:58:25+00:00 phase=1 -->
### p1-d2 · discovery · test_p4_f12 pinned the old status argv (phase 1)

tests/unit/test_isolation_preserve.py::test_p4_f12 matched argv[:2] == [git, status]; updated to the --no-optional-locks form.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a one-line test change; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

a two-line test change; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

three one-line argv changes sharing one comment; the shared fixture is already minimal

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-02T05:58:25+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

ran ruff format (rewrapped one test line), ruff check, mypy and bash -n: clean; re-stamped the isolation explainer as still true

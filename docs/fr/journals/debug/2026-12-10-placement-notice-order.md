<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-placement-notice-order

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-10T17:18:04+00:00 -->
### repro-1 · repro · kanban focus test fails alone: the R30 placement notice adds a line

Release run 48598501913 (main af00dd22a, after #1970) failed shard 3: tests/unit/test_triage_kanban_focus.py::test_a_multi_line_focus_failure_is_one_line expects one output line and got two, the first being fr.triage.placement_notice's notice. Repro: uv run pytest 'tests/unit/test_triage_kanban_focus.py::test_a_multi_line_focus_failure_is_one_line' --fr-ended from any checkout whose origin is derio-net/super-fr: fails every time.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-10T17:18:06+00:00 -->
### root-cause · root-cause · the notice's once-per-process flag leaks between tests, so the output depends on test order

placement_notice.notice prints once per process (_SAID) when the cwd checkout's origin is a scope repo and reads placement repo. Tests run from the super-fr checkout, so the first triage batch or queue CLI test in each worker prints it, and every later one sees nothing. Nothing resets _SAID between tests (only test_triage_placement_notice.py does, for itself). PR CI's 7-shard split put a different test first in that worker; release's 6-shard split put this test first, so it caught the notice.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-10T17:23:05+00:00 state=fixed -->
### fix-1 · finding [fixed] · autouse fixture starts every test with the notice already said

tests/conftest.py _quiet_placement_notice resets placement_notice and marks it said before each test; test_triage_placement_notice.py's own fixture resets it to see it. Before: the kanban focus test fails alone (repro-1). After: it passes alone, its module and the notice tests pass (20), and every triage/queue/batch unit test passes under -n 6 (5827).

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

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-10T17:25:09+00:00 -->
### review-1 · review · Review of the placement notice order fix: d-r1 (in), d-r2 (out)

One dispatched reviewer read tests/conftest.py's _quiet_placement_notice, placement_notice.py and the notice tests. It confirmed the fixture makes in-process tests order-independent, and that pytest sets up the conftest autouse fixture before the notice module's own _fresh, so reset() there wins. No test relies on the notice through a CLI path. It raised d-r1 (in) and d-r2 (out).

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-10T17:25:09+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · The fixture mutates the private placement_notice._SAID; a public helper next to reset() is sturdier

Reviewer: conftest appends to the private list directly; renaming it would break the fixture.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-10T17:25:09+00:00 state=open review_scope=out -->
### d-r2 · finding [open] (reviewer: out of scope) · A subprocess fr triage batch|queue test run from super-fr's checkout would still get the once-per-process notice

Reviewer: a fresh process has its own _SAID, which the fixture cannot reach; no unit test asserts on such stderr today.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-10T17:25:09+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: The fixture mutates the private placement_notice._SAID; a public helper next to reset() is sturdier

placement_notice.mark_said() (idempotent) beside reset(); the fixture calls it. test_a_notice_marked_said_prints_nothing_until_reset pins it.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-10T17:25:09+00:00 state=refuted resolves=d-r2 -->
### d-r2-resolved · finding [refuted] · resolves d-r2: A subprocess fr triage batch|queue test run from super-fr's checkout would still get the once-per-process notice

Not this bug class. A subprocess always starts with nothing said, so such a test would print the notice on every run and fail the first time it ran. That failure is deterministic and caught when the test is written, never order-dependent. No such test exists.

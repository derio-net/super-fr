<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-placement-notice-order

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-10T17:18:04+00:00 -->
### repro-1 · repro · kanban focus test fails alone: the R30 placement notice adds a line

Release run 48598501913 (main af00dd22a, after #1970) failed shard 3: tests/unit/test_triage_kanban_focus.py::test_a_multi_line_focus_failure_is_one_line expects one output line and got two, the first being fr.triage.placement_notice's notice. Repro: uv run pytest 'tests/unit/test_triage_kanban_focus.py::test_a_multi_line_focus_failure_is_one_line' --fr-ended from any checkout whose origin is derio-net/super-fr: fails every time.

<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-idle-and-answers--omp-idle-and-answers

<!-- fr:journal kind=repro scope=debug id=repro-idle created=2026-12-16T10:37:14+00:00 -->
### repro-idle · repro · omp: an idle run is not held at stop

gh2041 walk 2026-12-16 (omp 19.7.0, fr 9.4.2), evidence walk1/07: a probe run idle at spec-review (`fr run check --idle` in its worktree exits 3), the main session's turn ends, no fr nudge arrives, the stop goes through. In the base clone on main the same check answers {"idle": false, "reason": "no-run"}.

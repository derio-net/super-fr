<!-- fr:journal-schema=7 -->
# Journal: python-performance

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-30T18:37:48+00:00 input=true -->
### epic-input · discovery · Epic input

let's start the Python performance wayfinding

<!-- fr:journal kind=decision scope=epic id=speedup-or-scaling created=2026-12-30T18:44:51+00:00 decided_by=operator -->
### speedup-or-scaling · decision · Accept a measured speedup or a proven improvement in how total work grows

Q1. What evidence should justify shipping a performance change: a repeatable end-to-end speedup, or also a proven reduction in how work grows when timing is noisy?

Both options require equivalent results and failures, before/after command timings, and no material regression on small inputs or in peak memory.

speedup-or-scaling: Speedup or proven scaling improvement (recommended). Also accept less growth in total work across increasing input sizes, with a regression test. Report it as a scaling improvement, not a measured speedup.
speedup-only: End-to-end speedup only. Require a repeatable improvement beyond timing noise on a representative workload. Defer scaling improvements until the time savings are visible.

Operator answer: {"proof":"speedup-or-scaling"}

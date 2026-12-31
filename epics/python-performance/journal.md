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

<!-- fr:journal kind=decision scope=epic id=profile-before-persisting created=2026-12-31T07:50:12+00:00 decided_by=operator -->
### profile-before-persisting · decision · Keep reuse local first; persist only profiled immutable work

Q2. Should new reuse stop at a single read operation, or may a measured repeat-call bottleneck justify retaining immutable derived data across invocations?

Recording Q2 authorizes two pushes to the fr branch: append this decision to the python-performance journal, then save D2 and remove Q2 from the chart. No GitHub issues or product changes.

profile-first: Record the recommendation: start with operation-scoped reuse. Permit persistent caching only for immutable derived data when profiling still shows a repeat-call bottleneck. Recheck mutable inputs and live gate evidence every time.
operation-only: Record a stricter limit: keep all new reuse within one operation. Avoid persistent cache complexity even if repeat calls remain slow.
hold: Leave Q2 open; do not push.

Operator answer: {"q2":"profile-first"}

<!-- fr:journal kind=decision scope=epic id=measured-yaml-readers created=2026-12-31T07:52:18+00:00 decided_by=operator -->
### measured-yaml-readers · decision · Optimize only measured YAML readers and leave the wider migration with #1286

Q3. Should this epic own the full reader policy in #1286, or only the measured hot readers, leaving the wider migration with that issue?

Recording Q3 authorizes two pushes to the fr branch: append this decision to the python-performance journal, then save D3, update S5 and remove Q3. No GitHub issues will be created or changed.

hot-readers: Record the recommendation: optimize only YAML readers that command profiles show are costly. Give S5 its own scope and remove #1286 from its Issue cell. Keep #1286 separate for the wider migration and enforcement.
full-policy: Record the broader scope: keep #1286 as S5 and include the package-wide migration and enforcement, even for readers that do not affect command performance.
hold: Leave Q3 open; do not push.

Operator answer: {"q3":"hot-readers"}

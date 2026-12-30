<!-- fr:journal-schema=7 -->
# Journal: python-architecture

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-30T13:48:49+00:00 input=true -->
### epic-input · discovery · Epic input

let's focus on the python architecture first. what would that epic look like? Let's start wayfinding

<!-- fr:journal kind=decision scope=epic id=one-way-package created=2026-12-30T14:28:42+00:00 decided_by=operator -->
### one-way-package · decision · Keep one installation and enforce the command boundary across fr

Q1. How far should independence from the CLI go in this epic?

pilot: Two example operations only. Separate run resolution and acceptance reporting. Smaller investment, but the other reverse imports stay.
package: Enforce a one-way boundary across the existing fr package. Keep one installation. Remove engine imports of commands and guard against their return. Cover all eight proposed children.
standalone: Make the engine separately installable. Add a packaging and compatibility contract so other Python programs can use the engine without the CLI. More migration and release work.

Operator answer: {"boundary":"package"}
Enforce a one-way boundary across the existing fr package. Keep one installation. Remove engine imports of commands and guard against their return. Cover all eight proposed children.

<!-- fr:journal kind=decision scope=epic id=one-acceptance-observation created=2026-12-30T16:38:12+00:00 decided_by=operator -->
### one-acceptance-observation · decision · Use one completed observation per acceptance report

Q2. If inputs change during an acceptance report, is one completed observation sufficient, or should the report detect changes and withhold the result?

Recording this choice authorizes two pushes to the fr branch: append the Q2 decision to the epic journal, then save D2 in the chart after verification. No issue or code changes.

one-observation: Record one completed observation per report (recommended). Use the same result for rows and counts. No extra freshness check; a later report reads again. Keep read failures visible.
withhold: Record a change check. Withhold results when changing inputs are detected, at the cost of extra reads and possible refusals.
park: Leave Q2 open without either push.

Operator answer: {"q2":"one-observation"}

<!-- fr:journal kind=decision scope=epic id=startup-structure-and-timings created=2026-12-30T16:57:54+00:00 decided_by=operator -->
### startup-structure-and-timings · decision · Enforce command loading boundaries and report cold-start timings

Q3. Should startup improvements be judged by what gets loaded, with timings reported, or also by a latency budget on a reference machine?

Recording this choice authorizes two pushes to the fr branch: append the Q3 decision to the epic journal, then save D3 in the chart after verification. No issue or code changes.

structure-and-timings: Record structural budgets and report timings (recommended). Enforce which command families load, and report before/after cold-start times. No machine-dependent time threshold for now.
latency-gate: Also enforce a latency budget. Catch slowdowns even when imports do not change, but maintain a reference machine and account for timing noise.
park: Leave Q3 open without either push.

Operator answer: {"q3":"structure-and-timings"}

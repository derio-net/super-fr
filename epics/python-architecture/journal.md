<!-- fr:journal-schema=8 -->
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

<!-- fr:journal kind=discovery scope=epic id=python-epic-sequence created=2026-12-31T08:24:23+00:00 -->
### python-epic-sequence · discovery · Sequence Python architecture and performance without making either epic wait for the other

Give [Python architecture #2355](https://github.com/derio-net/super-fr/issues/2355) priority without waiting for it to finish before starting [Python performance #2375](https://github.com/derio-net/super-fr/issues/2375). Start the import guard and the performance baseline together. Capture the original command costs before refactoring changes them.

#### Suggested waves

These are planning recommendations, not scheduled batches or new prerequisites. Work within a wave can overlap. Use the child issues, not the parents, for delivery.

| Wave | Architecture | Performance |
| --- | --- | --- |
| 1. Foundations | S1 [#1724](https://github.com/derio-net/super-fr/issues/1724) import guard | S1 [#2376](https://github.com/derio-net/super-fr/issues/2376) command baselines |
| 2. Decoupling | S2 [#2356](https://github.com/derio-net/super-fr/issues/2356) command entry, S3 [#2357](https://github.com/derio-net/super-fr/issues/2357) publication context, S4 [#2358](https://github.com/derio-net/super-fr/issues/2358) isolation selection | S3 [#2377](https://github.com/derio-net/super-fr/issues/2377) debt history, S4 [#2378](https://github.com/derio-net/super-fr/issues/2378) epic reads |
| 3. Core operations | S5 [#2359](https://github.com/derio-net/super-fr/issues/2359) structured resolution outcomes, S7 [#2361](https://github.com/derio-net/super-fr/issues/2361) one acceptance observation | S2 [#1868](https://github.com/derio-net/super-fr/issues/1868) plan review |
| 4. Consolidation | S6 [#2360](https://github.com/derio-net/super-fr/issues/2360) run resolution, S8 [#2362](https://github.com/derio-net/super-fr/issues/2362) selective command loading | S6 [#2380](https://github.com/derio-net/super-fr/issues/2380) cost inside a single acceptance fold |
| 5. Optimization | — | S5 [#2379](https://github.com/derio-net/super-fr/issues/2379) YAML readers still costly in command profiles |
| 6. Assessment | Compare the combined result with the original baseline. | Profile what remains and apply the [deferred Blood criteria](../python-performance/journal.md#when-to-revisit-blood). |

**Required order at publication:** in the [architecture chart](epic.md), #2359 precedes #2360 and #2356 precedes #2362. In the [performance chart](../python-performance/epic.md), #2376 precedes all five optimizations. The charts' current `Needs` and readiness checks govern delivery, not these wave numbers.

**Preferences:** measure #2376 before #2361 and #2362 so the baseline captures duplicate folds and startup work. Prefer #2361 before #2380: remove the second fold before tuning the first. Leave #2379 until repeated reads have been removed; only optimize parsing that still matters. Refresh the affected measurements after overlapping changes land, preserving the original comparison so no saving is counted twice.

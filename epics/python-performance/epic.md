---
issue: derio-net/super-fr#2375
fr_schema: 2
---
# Python performance: make frequent fr commands faster without weakening their answers

## Brief

Shorten the wait for plan review, an acceptance answer, a debt report or an
epic lookup as a repository grows. Measure the whole command before choosing
what to change. A faster answer is useful only if it names the same work,
preserves the same failures and is still true on the next invocation.

### What we know

- On the old layout, #2024 attributed 385 of 397 seconds to Git. Batching in
  PR #2026 took one fold from 223 seconds to 9. That fix shipped. Its lesson is
  to separate waiting for other processes from Python work, not to promise
  that speedup again.
- At product `bafebe38b164`, plan linkage, verification and gate coverage ask
  separately for overlapping inputs. The 18,172 subprocesses in #1868 were
  for 236 plans in one test, not a single CLI invocation. Compare both paths:
  CLI Git reuse and a direct library call have different lifetimes.
- The placement tree at `5ebbf0ab9ba2` holds 537 features, 294 plans, 282 specs
  and 309 run cursors. Epic status reads even archived cursors for spec links.
  PR #2338 has landed. Measure remaining spec and cursor reads on top of
  that change; do not count the scans it already removed.
- The YAML example in #1286 is an old, single large matrix. Today's fragments,
  plans and cursors have different sizes and reader contracts. Separate the
  cost of parsing once from the cost of repeated reads. If a caller stops
  reading the same file twice, count that saving there, not again under YAML.

### How to compare

Start with a small checkout and a growing history. Vary one source of work
at a time: merged features, active plans, charts or cursor volume. Compare
fresh processes against identical inputs on the same host, both on first use
and on repeat. Record revision, placement, sizes, machine load, variability
and peak memory. Separate Python CPU, Git processes and time, forge calls and
waiting, files and bytes parsed, and fold counts. Do not add overlapping times.
Keep network variability out of local comparisons; report live waits separately.

For repeat calls, compare against the best operation-local version, not just
the original. Include the cost of populating and validating any persistent
cache. Keep the product commit fixed while changing a placement ref, a local
edit or a gate result independently. The next answer must reflect each change.

Use the same inputs to compare outputs, ordering, warnings, exit status and
any writes. Include unreadable inputs and a change between reads. No omitted
history, stale approvals or silent empty answers. A small repo should not pay
for a large one's shortcut. If the measured cost is gone, report that finding
and drop the proposed optimization rather than introducing machinery.

## Vocabulary

- **Fold:** deriving effective acceptance rows, including contested rows,
  amendments and the evidence needed to admit them.
- **Structural cost:** work a command does as one input grows, such as Git
  launches per open plan or spec parses per chart.
- **Repeat:** another process on the same inputs, not a second call against
  globals left in memory. A batch of library calls is a separate workload.
- **Operation:** one report or an explicitly fixed batch of reads. A new
  request, even in the same process, starts a new observation.
- **Immutable input:** identified by exact content and interpretation, not by
  a branch name or the product HEAD alone. Live gate evidence is not immutable.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Require a repeatable end-to-end speedup or a regression test proving that total work grows more slowly across increasing input sizes. Report which was demonstrated. In both cases show before/after command timings, equivalent results and failures, and no material regression on small inputs or in peak memory. | speedup-or-scaling |
| D2 | Share work within one operation first. Only persist immutable derived data if profiles still show a repeat-call bottleneck. Recheck mutable inputs and live gate evidence on every new operation; never reuse an old verdict. | profile-before-persisting |
| D3 | Optimize only YAML readers that command profiles show are costly. S5 is separate from #1286, which owns the package-wide migration and enforcement. | measured-yaml-readers |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | command-cost-baselines | #2376 | | Make before/after command profiles reproducible on small and history-heavy inputs. Cover the workloads below, with `fr run check --idle` and `fr acceptance status --brief` as frequent-call controls. Distinguish fixed startup cost from work that grows. |
| S2 | plan-review-reads | #1868 | S1 | Reduce repeated settings, spec, workflow and matrix work in `fr plan self-review` and a fixed corpus of reviews. Keep ordered diagnostics, exemptions and gate coverage; independent library calls must still see changes. |
| S3 | debt-history-reads | #2377 | S1 | Make `fr debt --offline` spend less time dating plans as the number of open branches grows. Compare activity from local and pushed history, preserving merge ages, unknown dates, stale classifications and ordering. |
| S4 | epic-read-scaling | #2378 | S1 | Reduce remaining spec and cursor work in `fr epic check --offline` and `fr epic status --offline` as charts and runs accumulate. Preserve archived and cross-feature links, every unreadable input and the distinction between absent and unknown. |
| S5 | yaml-reader-cost | #2379 | S1 | Reduce parsing cost in the commands S1 identifies, using `fr.yamlio` where equivalent. Preserve each reader's duplicate-key behavior, source locations, foreign-input limits and fallback without libyaml. Leave writers unchanged. Demonstrate the gain on the affected commands, not just a parser benchmark. |
| S6 | acceptance-history-cost | #2380 | S1 | Reduce work inside one acceptance fold in `fr acceptance check` and its readers. Under D2, distinguish processing fixed history and fragment bytes from deciding which versions and evidence count now. Preserve merge order, contested and retired rows, local edits, gate changes and failures. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- Python architecture (#2355) owns command loading and reducing status and
  summary to one fold. Measure those paths here without claiming their gains.
  Rebaseline after overlapping changes land; the other epic need not finish first.
- No native port or integration, daemon, blanket cache keyed by HEAD, or reuse
  of mutable gate decisions. Report any remaining CPU cost separately.
- No changes to publishing, scheduling, trust, CI sharding (#2354) or agent
  costs (#597). The temporary cost of converting an old branch on read (#2030)
  is not a baseline for an already converted repository.


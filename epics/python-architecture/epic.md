---
fr_schema: 1
---
# Python architecture: change one part of fr without loading or rewriting the rest

## Brief

A change to how fr reports a result should not change how it decides or commits
that result. A caller asking for one answer should not have to start the whole
CLI or reconstruct an answer from terminal text. Explore a one-way boundary
inside the existing Python package, with run resolution as the write example
and acceptance reporting as the read example.

This follows the November architecture sweep (#1318), not another inventory of
large files. At `ebbf5e5f4ae4`, seven modules outside the CLI import `fr.commands`
at eight sites: repository lookup (one), publication context (three), isolation
selection (three) and record resolution (one). These are different jobs, not
a reason for a common service framework.

- Today `fr.record.apply` calls back into `run_cmd`. The in-process resolver
  captures stdout and drops its first line to recover notices. A different
  rendering should not change the result consumed by a record.
- `fr acceptance status` and `summary` ask separately for the matrix and for
  contested and retired rows. Under quiet and stealth that can repeat the fold.
  `fr.debt.engine.acceptance_debt` already takes these from one result.
- `fr.cli` imports all command families at entry. Compare cold invocations of
  `fr --identity`, `fr run check --idle` and `fr acceptance status --brief`
  before and after each relevant change. Distinguish imports, folds and Git
  calls from elapsed time. No speedup is assumed.

Each child should stand on its own. Use existing verdicts, the run write ledger
and the acceptance fold rather than introducing parallel rules. Compare outputs,
exit statuses and the effects that did and did not land. Keep exceptions visible
as the boundary shrinks. The first useful changes need not wait for a package
reorganisation.

## Vocabulary

- **CLI:** the entry points and command adapters that interpret arguments,
  assemble collaborators, print and exit.
- **Engine:** the Python operations and domain rules those adapters call.
  An operation can coordinate I/O without depending on a command or a console.
- **Reverse import:** engine code reaching into `fr.commands` or `fr.cli`,
  even from inside a function. An entry point loading the CLI is not one.
- **Observation:** one evaluation of a query, not a permanent cache or an
  atomic snapshot across Git, local files and the forge.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | engine-boundary-checks | #1724 | | Catch new reverse imports and show how a protected operation reached CLI code, including indirect and dynamic loading on exercised paths. Distinguish existing exceptions from regressions. |
| S2 | command-entry-policy | | | Give repository lookup and entry checks a home below the CLI. Keep identity checks before migration, read-only exemptions intact and failures visible without an engine calling a command. |
| S3 | publication-context | | | Let configuration, placement and change fragments find the remote and the right approval journal without loading push or run commands. Keep each caller's authority and refusal rules. |
| S4 | isolation-target-selection | | | Let start, adoption and isolation select a backend without private command helpers. Preserve external detection, creation defaults, recorded modes and the difference between reuse and resume. |
| S5 | structured-resolve-outcomes | | | Give flag and record callers structured results, ordered notices, holds and refusals. Keep their distinct terminal output without deriving data from printed lines. |
| S6 | run-resolution-operation | | S5 | Let both callers use one resolution operation outside the CLI. Preserve gate order, retry safety and the existing commit boundary: restore a refused record before a commit, never undo a landed commit. |
| S7 | acceptance-observation | | | Derive each status or summary from one fold, including contested and retired rows. Keep local evidence, ordering and unavailable states distinct, without carrying live decisions between requests. |
| S8 | selective-command-loading | | S2 | Use the shared entry checks while loading only what a normal invocation needs. Keep identity and version lightweight, and preserve complete help, completion, generated command references and embedded invocations. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
| Q1 | How far should independence from the CLI go in this epic: two example operations, an enforced boundary across the existing fr package, or a separately installable engine? | S1, S2, S3, S4, S5, S6, S7, S8 |
| Q2 | If inputs change during an acceptance report, is one completed observation sufficient, or should the report detect changes and withhold the result? | S7 |
| Q3 | Should startup improvements be judged by what gets loaded, with timings reported, or also by a latency budget on a reference machine? | S8 |

## Non-goals

- No native rewrite, accelerator interface, daemon, new persistence format or
  process-wide cache of gate decisions.
- No changes to approval rights, gate policy, artifact compatibility, runner
  protocols, scheduling or the meaning of a workspace. Preserve machine consumers
  of CLI output, including recovery through `fr pickup`.
- No uniform line limit, universal Git wrapper or wholesale move into new folders.
  The broader YAML reader work stays with #1286; ordinary, duplicate-checking and
  bounded foreign-input readers have different contracts.
- This is not the Architecture report UI (#2321) or an operational telemetry service.
  The chart does not schedule work or publish issues.


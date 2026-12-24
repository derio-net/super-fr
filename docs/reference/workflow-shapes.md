---
title: "Workflow shapes and the run cursor"
tldr: |
  A workflow shape is a YAML manifest listing the steps of a pipeline; the run cursor records where one run is. This page covers the commands, where a shape name is found, and how to override one.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/workflow/**
  - packages/fr/src/fr/run/**
  - packages/fr/src/fr/commands/run_cmd.py
  - plugins/super-fr/defaults/workflows/*.yaml
reviewed: 2026-12-22 a log of a run that failed, was killed or was cut off is refused as test evidence (#1942); 2026-12-23 the solo decision reads a ticket source; `fr run ready` never migrates (#2186); 2026-12-22 --reopen-debug also reopens a delivered fix while its PR is open (#2174); 2026-12-21 still true; omp's session reader ends a backgrounded bash call at its own `job_result`, no step or shape change (#2155); 2026-12-21 the cursor's path, a shape override's copy and the disabled-shapes key say which placement they mean, quiet first, and the old `docs/superpowers/workflows/` override is the `repo` layout's (docs-placement-accuracy); 2026-12-20 still true; deliver's derived `docs` witness passes the placement `fr docs check` reads to the same evaluation, no step or shape change (docs-placement-accuracy); 2026-12-20 the three shipped shapes are schema 2 with stations and delivery continuation, handing a delivered PR to the existing lifecycle owners; an @1 cursor resolves to the frozen version-1 definition (spec 2026-12-batch-workflow-solo); 2026-12-17 malformed omp parent paths leave a child unobservable, no step or shape change (gh2061); 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true after run-name-followups (#2055, fr run refuses a cursor whose run field names another run than its file); 2026-12-16 still true; the close-out brief names ops-gated runs, no step or shape change (gates-and-queue R29a); 2026-12-15 still true; the run cursor is stamped version 13 so an attempt may name the harness omp, and fr reads omp's session id from PI_SESSION_ID, no step or shape change (omp-harness R13, R22); 2026-12-15 still true; every_cursor names a converted run by its own run id, not the clean layout's file name (clean-layout-run-id), no step or shape change; 2026-12-13 still true; one module now says where each of fr's files is, and no file moved (fr-branch-layout); 2026-12-13 still true; under quiet fr finds the request label on fr-config, which no claim here names (quiet-ci-label); 2026-12-12 page still true; the Definition of Done now finds a run's spec in whichever feature root holds it (gate-after-move-to-quiet); 2026-12-10 still true; a suite log''s freshness reads a directory holding ignored entries through its entries, and the old artifact root is not code (suite-freshness fix), no step or shape change; 2026-12-09 quiet-cutover phase 2, a cursor''s emitted paths below the old root docs/superpowers are read below docs/fr (R48), no step or shape change; 2026-12-09 still true; OpenCode observation reads message items from `session_part` rows as well as inline content (opencode-dispatch-reader), no step or shape change; still true; 2026-12-08 run.cursors gained `every_cursor`, no step or shape change, still true; 2026-12-03 still true after merging main (fr 9.1.0) into bookkeeping-lane-cost; fr.run.code_tree''s docstring names the reads_records tests as what the bookkeeping lane runs (R15), no step or shape change; 2026-12-03 still true after merging main (fr 9.1.0) into bookkeeping-lane-cost; fr.run.code_tree''s docstring names the reads_records tests as what the bookkeeping lane runs (R15), no step or shape change; 2026-12-02 Hand off needs a readable transcript, Grow does not, and a changed set of leftovers is asked again (run-leftovers-phase lens review); a lens step with no phase step before it adds no phase; the run''s own leftovers, the generated leftovers phase, the one-time return from the lens step, the over-budget question and the reviewer-id rule (run-leftovers-phase); 2026-12-02 still true; `fr run start` first moves an older consumer-pipeline fr pin forward as its own commit (fr/run/repin.py), no step or shape change (consumer-ci-pin R6, R7); 2026-12-02 still true after the hygiene sweep (internal readers, guards and one supervisor log line; no behaviour this page states); 2026-12-02 Hand off needs a readable transcript, Grow does not, and a changed set of leftovers is asked again (run-leftovers-phase lens review); a lens step with no phase step before it adds no phase; the run''s own leftovers, the generated leftovers phase, the one-time return from the lens step, the over-budget question and the reviewer-id rule (run-leftovers-phase); 2026-12-02 still true; `fr run start` first moves an older consumer-pipeline fr pin forward as its own commit (fr/run/repin.py), no step or shape change (consumer-ci-pin R6, R7); 2026-12-02 still true after the hygiene sweep (internal readers, guards and one supervisor log line; no behaviour this page states); 2026-12-01 still true; brainstorm, spec-review and deliver also refuse a spec''s post-merge operator prose, and deliver a hand-written after-merge PR-body section, no step or shape change (post-merge-steps R2-R4); 2026-12-01 still true; fr.run.cursors now also holds find_run and its lookup errors (gate-blockers-shared p3-r3), which this page does not describe; 2026-12-01 still true; brainstorm, spec-review and deliver also refuse a spec''s post-merge operator prose, and deliver a hand-written after-merge PR-body section, no step or shape change (post-merge-steps R2-R4); 2026-12-01 still true; fr.run.cursors now also holds find_run and its lookup errors (gate-blockers-shared p3-r3), which this page does not describe; 2026-11-30 still true after batch ci-evidence-truth (verify_ci reads a gate that failed in a cancelled run as superseded and waits while HEAD''s own CI runs, no shape change); 2026-11-30 the close-out brief names `fr tester gate --run <id>` for a run with a tester gate instance, and the Definition of Done reads gate instances (tester-gate-walker R5, R22); 2026-11-30 still true; fr.run.code_tree''s docstring now names ci_lane.py''s mirror and the bookkeeping lane''s limit, no step or shape change (run-state-ci-cost R11, R15); 2026-11-30 closeout-across-release phase 2, the close-out brief brings the housekeeping workspace up before the Test Plan; the page''s claim about the brief is unchanged; 2026-11-30 still true after batch ci-evidence-truth (verify_ci reads a gate that failed in a cancelled run as superseded and waits while HEAD''s own CI runs, no shape change); 2026-11-30 the close-out brief names `fr tester gate --run <id>` for a run with a tester gate instance, and the Definition of Done reads gate instances (tester-gate-walker R5, R22); 2026-11-30 still true; fr.run.code_tree''s docstring now names ci_lane.py''s mirror and the bookkeeping lane''s limit, no step or shape change (run-state-ci-cost R11, R15); 2026-11-28 the old workflows directory is read only before fr 9.2 (S1 follow-ups R2); 2026-11-28 the per-kind variable stops working in fr 9.2 (S1 follow-ups R6); a cli step (`kind` cli) that names a `.fr/` path is refused with exit 2 under quiet and stealth, and this page now says so (R12); 2026-11-28 workflows.disabled withdraws a shape from start, rebind and adopt; started runs continue (alacarte R2, R3); 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage''s final line that read it (ops-gate-truth R17-R20); 2026-11-28 still true after batch silent-failures (adopt prints a warning line when a PR state cannot be read; no step or shape changed); 2026-11-28 still true; run-verdict slice 6 moved the operator gate''s provenance into fr/run/provenance.py (the last of; 2026-11-28 the old workflows directory is read only before fr 9.2 (S1 follow-ups R2); 2026-11-28 the per-kind variable stops working in fr 9.2 (S1 follow-ups R6); a cli step (`kind` cli) that names a `.fr/` path is refused with exit 2 under quiet and stealth, and this page now says so (R12); 2026-11-28 workflows.disabled withdraws a shape from start, rebind and adopt; started runs continue (alacarte R2, R3); 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage''s final line that read it (ops-gate-truth R17-R20); 2026-11-28 still true after batch silent-failures (adopt prints a warning line when a PR state cannot be read; no step or shape changed); 2026-11-28 still true; run-verdict slice 6 moved the operator gate''s provenance into fr/run/provenance.py (the last of #1519), no behaviour change; 2026-11-28 still true; run-verdict slices 3-5 moved the deliver gates, briefs and evidence verifiers into fr/run (deliver.py, brief.py, evidence/), no behaviour change (#1519); 2026-11-27 still true; run-verdict slice 2 moved the lookup cluster into fr/run/steps.py, no behaviour change (#1519); 2026-11-27 still true; run-verdict slice 1 moved code into fr/run, no behaviour change (#1519); 2026-11-27 write ledger moved to fr/run/writes.py (#1515), page still true; 2026-11-27 still true, import-only change (plan_ops split); 2026-11-27 still true; shared-helper refactor (batch arch-shared-helpers), no behaviour change; 2026-11-25 the shipped fr-debugging shape (debug, review, deliver) and the debug artifact, a path that must exist (batch-merge-readiness R10, R11); 2026-11-25 repo shapes move to `.fr/workflows/` in the configuration space, shipped shapes to `plugins/super-fr/defaults/workflows/`, `FR_SHIPPED_DEFAULTS_DIR` replaces the per-kind variable, and an unprotected quiet or stealth configuration branch''s shape is ignored (S1 R7, R9, R15, R16); 2026-11-25 still true after ci-economy (verify_ci reads a cancelled gate as pending and refuses a stranded one, no shape change); 2026-11-24 still true; resolves gain the design-shape and shape-file refusals and adopt moves the shape file, no step or shape changes (show-me-visuals); 2026-11-24 still true; cursor writes are atomic, a save refuses another command''s newer cursor, and a cli step has a timeout and a bounded stored output (batch run-durability). 2026-11-23 still true; the Python 3.14 floor reformats covered code (unparenthesised `except A, B:`, PEP 695 generics), syntax only (#1589); 2026-11-23 the deliver brief gains a `settle` line and the close-out brief a settle step after the housekeeping PR, no shape change (pr-readiness-wait R9, R10); deliver derives a `settle` witness last, exit 75 while the PR is not settled (pr-readiness-wait R8); 2026-11-21 still true; deliver''s hand-off names fr ops gate --run for a devops-gated run, no shape change (gh#1614); 2026-11-19 still true; run_cmd gained the declared `tests ci` brief key and the advisory-log refusal, no shape change (local-suite-cost); 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); still true; 2026-11-19 explicit merge targets preserve existing run steps and evidence; target alignment applies to review, delivery and PR creation. 2026-11-18 still true; deliver''s owed closing check now counts an issue URL only on the repo''s forge host (owed-followups), no shape change. 2026-11-17 still true; visual.py asks git check-ignore through fr.git.is_ignored, and fr run adopt names a plan''s run after its folder (batch-acceptance-edits). 2026-11-16 still true; run_cmd.py gained the deliver check that a discharged owed issue is closed by the PR body. 2026-11-15 the deliver-evidence fixes (stale fresh log, forge read, capture wrappers) change no shape, and closeout.py changed only the DevOps brief of a finished stage (batch gate-truth)'
---

# Workflow shapes and the run cursor

`/fr-goal` is not a long prompt. It is a **workflow shape**: a YAML manifest. The manifest
lists an ordered set of steps and the runner capabilities that it needs. It also names the
unit that the shape works on as a whole (`run`, `phase` or `spec`).

For [phase dispatch](dispatch-lifecycle.md), the plan and spec must be reachable on
the default branch under `repo`. Under quiet the bridge checks the actual files on
`origin/fr`, even when the shape names fewer inputs.

`/fr-goal` with no argument uses the shape named `fr-goal`. `/fr-goal fr-goal-light` picks
another shape. The shapes super-fr ships are in
[plugins/super-fr/defaults/workflows/](https://github.com/derio-net/super-fr/tree/main/plugins/super-fr/defaults/workflows).

`/fr-debugging` keeps its three steps: `debug`, `review`, `deliver`. A fix needs no plan.
Record the cause and fix in its debug journal. In the debug record, declare follow-up
operations and tester steps, or give a reason why none are needed. The shape declares
it: `debug` emits `followup`, and `review` and `deliver` list it in `needs`. So review
checks that declaration alongside the fix, and delivery carries its reviewed digest. A
human check due before merge must pass before
delivery. A pre-merge operation holds the merge instead. After merge, each required
environment needs its own pass.

## Who does a step?

In a `schema: 2` workflow, `staffing: solo` is the default. One session drives the cursor.
It runs skills in the order listed and dispatches a named agent as a child in the same
workspace. Reviews still need independent reviewers. The `station` names the role, not
a model, a permission or a second workspace. For example:

```yaml
workflow: critique
schema: 2
unit: run
staffing: solo
steps:
  - id: read
    kind: agent
    station: reviewer
    skill: [editorial:read, editorial:critique]
    agent: editorial:reader
    emits: [report]
```

The three shipped shapes, `fr-goal`, `fr-goal-light` and `fr-debugging`, are `schema: 2`
with `continuation: delivery`. Each step has its station:

- `product-owner`: brainstorm.
- `architect`: plan.
- `developer`: implementation, debug and delivery.
- `reviewer`: every agent review (spec, spec-and-plan, phase, lens and the debug review).
- `engine`: the commands, which include `plan-review` (`fr plan self-review`), and the phase
  group.

After delivery the run hands the pull request to the existing owners: `ops-pre`, the merge
queue, `ops-post` and `tester` per instance, then the close-out. A run started on an earlier
shape keeps the
frozen version-1 definition its cursor recorded (`fr-goal@1`).

Use `station: engine` for a `cli` command or a group that iterates over phases. A CLI
records its command result only. Put `evidence` and `emits` on the agent responsible
for them. Give each member its own station. A workflow that needs continuity can name a `coordinator`
with a `station` and a `reason`. The driver then leaves a handoff at every boundary.
It gains no authority to answer questions or approve changes.

### Which work can start now?

`fr run status <id> --json` and `fr pickup --run <id> --json` show the same
`unit` as the dispatch brief. Version 1 of this object names the run, owning
step, item and attempt, the role, ordered skills, named child, evidence,
logical inputs and their revisions. Read `action`, `blockers` and `wake`
before acting. A local checkout is not proof that the product branch and the
placement have both published those inputs. The command uses fetched refs;
it does not fetch or install anything.

One driver loads skills in order, or gives them to the named child in the
current workspace. Even a review that lists only skills needs an independent
child, not the driver or an earlier reviewer. Before dispatch, report missing
capabilities with `fr run advance <id> --missing-skill <name>` or
`--cannot-dispatch`. Restore the capability, then use `--available`. Do not
execute a skill name as a command. An interrupted command holds for inspection:
a missing receipt does not mean the command had no effect.

On a schema-2 run, keep `ticket` in the issued template. Pass it as `--ticket`
to a flag-based `fr run resolve`. The driver supplies both `--ticket` and
`--revision` from the issued unit to `fr run claim`, `fr plan create` and
`fr pr create`. Use the successor revision after a verified transition, never
a replacement ticket to finish an old request. A late response cannot
finish a replacement. For an input the step also emits, include
`edits: {spec: {before: <issued digest>, after: <result digest>}}` when
correcting the spec. A change to another input cannot be accepted as a correction.
The shipped `spec-review` and light `spec-plan-review` steps declare `spec:edit`.
The reviewer is read-only. The driver fixes the issued file and records its
before and after SHA-256 digests on the same ticket. Do not supply `emitted.spec`:
the ticket already identifies the file. The record must resolve an in-scope
finding from this review as fixed. Omit `edits` if nothing changed. On the light
path a plan correction still requires a new ticket and a fresh review.
A changed workflow is checked before issuing new work. For a held ticket restore
the issued terms or abandon the attempt before asking for a new one. Use
`fr run reshape` for structural changes, not a second dispatch.

### How do I stop at one review?

For a reviewed design without implementation, start `fr-goal` with `--driver standalone
--stop-after spec-review`. A stop survives a restart. Read the handoff with `fr pickup
--run <id>`, then use `fr run advance <id> --continue` when you want the next step.
An ordinary advance does not resume a deliberate pause.

`--stop-after brainstorm` stops at the design itself. Use `plan` or `plan-review` for
a plan or a checked plan. Select a member only once the run has emitted the plan.
For example, after implementation, `fr run advance <id> --stop-after implement
--stop-phase 2 --stop-member review-phase` asks for the next owed review, not for
any work to get there. Use `--continue` too if the run is paused. The phase must be
agentic. A pause is not a review, and a stop on the last step leaves the run finished.

Ordinary `fr run adopt` writes immediately. Replacing an existing run
with `--supersede` previews the replacement unless you pass `--yes`.
For a debug fix already under review, use `fr run reshape <id> --reopen-debug`
to preview reopening the declaration, review and delivery together. It also reopens
a delivered fix while its PR is open, for a head that moved after delivery.

For a document without a cursor, preview the next review before adopting it:

```bash
fr run adopt <spec-file> --stop-after spec-review --preview
fr run adopt <spec-file> --stop-after spec-review --expect <revision-from-preview>
```

For the combined check, name the plan directory and use `--workflow fr-goal-light
--stop-after spec-plan-review`. For the mechanical check use `--stop-after plan-review`;
the spec journal must already show the required review and no open findings. If the
inputs change, preview again. A debug review needs the existing fix run.

A schema 2 CLI command runs once, never inside a loop. A flat agent loop issues one
attempt per agentic phase. Groups have only agent members. Neither form of loop takes
an operator gate. Older runs retain their recorded shape version, including the
packaged schema 1 definitions or a compatible repo override. `fr run reshape <id>`
previews a compatible upgrade. Repeat with `--yes` to apply it. Reconcile open
attempts first. A completed fix that still awaits delivery returns to its declaration
and independent review; the old review remains in history, not as proof.

Each schema 2 unit, including a failed return or a phase member, ends in a commit.
Commit product edits first. A local repository without a remote keeps results local.
If publication stops, `fr pickup --run <id> --json` identifies the pending boundary.
Use `fr run advance <id>` from its original workspace to reconcile it. Do not edit
the branch or rerun the step. Recovering a failed step publishes its failure; only
advance again if you intend to retry the work. An uncommitted cursor or a lost
command with no recorded result needs inspection: the command may already have
taken effect. Use the record's `journal` entries for journal changes, not `edits`.
For an edited spec or plan, emit the same artifact with its before and after digests.
Under `git.push: ask`, answer the exact
request for that boundary, even if the product head is unchanged. Permission to push
does not authorize a draft PR. Under `repo`, each push to a PR branch can trigger CI.
Prefer `quiet` to publish state alone on `fr` without a product CI run. When both code
and state change, quiet pushes both together. Under `stealth`, state goes to the
tracking repo; local code is not available on another host until you authorize a
product push at delivery. An abandoned attempt cannot spend the original approval.
If opening a draft loses its reply, retry the identical `fr pr create` from the
same workspace. It checks the existing draft instead of opening another. If the
draft cannot be matched, inspect it on the forge before proceeding. Each such refusal
names the intent file fr keeps outside the checkout. Once the forge shows that no PR was
made for the branch, delete that file to release the intent. A retry before then only reads
the forge and never opens a second draft.

For a unit that requires tests, use a fresh full-suite log or `tests=ci`. A fast
tier is advice only. Include a final `exit=0` in a successful local log when the
test command is not observable. For a `done` return, fr refuses the log of a run
that failed, was killed or was cut off. The status of the command around the run
does not change that. CI must cover the pushed code and the open PR's
current base. If publication was interrupted, recovery checks the proof again.
If the checks are pending, exit 75 keeps the ticket: retry that same return after
they finish. For a deferred draft use `fr pr request-ci` when ready. A missing,
cancelled or failed gate is not proof. After a fix or a change to the base, fetch
the base and obtain fresh proof rather than reusing the old result. A stealth
phase needs local proof before delivery; do not publish early to get CI.

## The commands

```bash
fr run start <shape> --branch <b>     # resolve the shape, ensure the workspace, start the cursor
fr run target <run-id> --base <b>     # record a fetched non-default merge target before lens review
fr run advance <run-id>               # run the next cli step, or print the next agent brief
fr run resolve <run-id> --step <id> --state done   # record an agent step's outcome
fr run status <run-id>                # the cursor and every step's state
fr run dod <run-id>                   # the run's Definition of Done; exit 1 while an item is owed
fr run adopt <plan-dir>               # give work already under way a cursor (writes it at once)
fr run adopt <plan-dir> --supersede   # replace a stranded run, keeping its history (preview unless --yes)
fr run reshape <run-id>               # move a drifted cursor onto the shape's current steps (preview unless --yes)
fr workflow check <shape>             # validate a shape; --all checks every one found
```

With `fr run start --issue <number>`, choose one piece of work. An issue with any
native children, including closed ones, or a valid [epic index](../epics.md) from
a trusted author is refused. At `deliver`, a pull request may reference a parent
with open children (`Refs #123`) but may not close it, even with a minimal body.

`fr run dod` writes no artifact itself. The CLI-entry gate may migrate first, as for every
`fr run` verb but `fr run ready`. fr derives the Definition of Done from the run. It holds the items
of each post-merge gate, the plan's `[manual]` phases and the open `owed` entries of the
run's journals. The close-out brief and the DevOps brief that `fr pickup --run` prints end
with it. For a run that holds a tester gate instance, the close-out brief also names
`fr tester gate --run <id>`, which walks the tester steps and rows at your terminal.

The cursor is a git-tracked file. Under the quiet and stealth placements it is
`runs/<run>/run.yaml` below the feature's directory on the placement branch, and after
merge it is frozen. `fr settings paths` prints the directory as `FR_RUNS_DIR`.
Under `repo` it is `docs/fr/runs/<run-id>.yaml`, a sibling of the journals. If only the last
`deliver` was pending or running when the branch landed, `fr archive --branch`
can record that the run closed without verified delivery. `fr pickup --run`
then reports that fact instead of a normal brief. The step is **not** `done`;
neither the cursor nor its evidence changes.

fr writes the cursor to a temporary file and then replaces the old file with it. If a write
fails, the last cursor stays as it was. Each `fr run` command records the cursor that it read.
If a different command changes the cursor before this command saves, this command stops with
exit code 2 and writes nothing. Run the command again to act on the new cursor.

A `cli` step can run for 600 seconds. After that time, fr stops the step and all the
processes that it started. The step is then failed with exit code 124. To change the limit,
set `FR_CLI_STEP_TIMEOUT` to a number of seconds, or to `0` for no limit. The cursor
keeps only the last 16 KiB of the step's output. A first line tells how much fr removed.

A run without an explicit merge target keeps the remote-default behavior. Use
`fr run target` before lens review starts when the change will merge elsewhere.
It records `base_branch` without replacing the run or clearing its steps. The
same target supplies lens rules, the review diff, delivery docs/proportionality
checks and draft PR creation. A later `--base` cannot contradict that target.

`deliver` derives its `settle` witness after every other witness. It also comes after
every `deliver` gate on the PR: placement, acceptance, the run's own leftovers, unaccounted
items, the PR body and the exit guard. It runs before the label sync. Only the check for emits that were not given
comes after it. It reads the
conflict state and the CI state of the PR under the `git.settle` modes, and it does not
wait. Under `fix`, a failing state refuses the resolve. A state that is not known yet
stops the resolve with exit 75, and the cursor does not change. Run `fr pr settle --wait
<seconds>`, then resolve again. The witness is `off` when both keys are `off`, and
`managed` on a branch that the wave driver owns. It is `merged` when the run's PR has
merged and no other PR is open. When the origin remote is a local path or a `file://`
URL, no forge can answer, so the witness records `unsupported` and refuses nothing.

## The run's own leftovers

A leftover is a finding that the run moved out of scope without your answer. It is a
reviewer's `in` finding, or a note of the run itself, that a record resolved `out-of-scope`.
The run must fix it, or you must let it stand (`answered_by: operator` on its out-of-scope
record). The reviewer ids are `p<N>-r<k>`, `d-r<k>`, `s<k>` and `l-<lens>-r<k>`. A note of
the run uses another id. fr refuses a reviewer id that no reviewer returned.

Before the grouped `for_each: phase` step completes, fr looks for leftovers in the spec and
plan journals. If it finds leftovers, it adds one agentic phase to the plan, with one task for
each leftover. It writes the `leftovers-phase` decision in the plan journal and opens each
leftover again. Then the group dispatches the new phase as a usual phase.

The step whose evidence includes `lenses` does the same for lens leftovers, one time in each
run. Then fr adds a lens leftovers phase (`leftovers-lens`) and moves the run back. The phase step
becomes `running`. Each step after it, up to the lens step, becomes `pending`. These steps
keep their closed attempts, but fr removes their evidence. After the new phase, these steps
run again. This is the only time that a cursor moves back. `fr run check --idle` sees this
as a move of the cursor. If the second lens review has leftovers, `deliver` refuses them.

If the shape has no grouped `for_each: phase` step before the lens step, fr adds no phase.
The lens step completes, and `deliver` does not accept its leftovers.

If the change is more than two times the plan's estimate, fr asks you first. It also asks
when it cannot read the size or the estimate. The command stops with exit code 2, writes
nothing and prints a request id. Answer `Grow <id>` to add the phase, or `Hand off <id>` to
file one issue for all the leftovers. When the change is in its estimate, fr does not ask.

fr reads your answer in the session transcript. If it cannot read the transcript, it accepts
`Grow` with a note, and it refuses `Hand off`. The request id is for one set of leftovers. If
the set changes, fr asks again with a new id.

`journal-check` and `deliver` refuse a leftover, and `fr journal file` does not file one.

`fr workflow check` validates the schema, duplicate step ids, `needs` that point nowhere,
cycles and unknown capabilities. CI runs it on every shipped shape.

## Where a shape name is found

The first hit wins:

1. `.fr/workflows/<name>.yaml` in the repo's configuration space: your override, used whole.
   That space is the product checkout under `repo`, or the `fr-config` branch under `quiet`.
   Under `stealth` it is `<target-dir>/.fr/` on the tracking repo's `<branch>-config`.
   Both branches need enforcement by default. Only `quiet` accepts an
   [owner grant](../merge-protection.md#trust-one-quiet-configuration-commit).
   fr reads the authorized commit, not a local override. When it confirms that
   neither authority applies, it continues to the shipped sources. A failed
   policy read or fetch instead stops the command.
2. `$FR_SHIPPED_DEFAULTS_DIR/workflows/<name>.yaml`, when that variable is set. This is the
   escape hatch for tests and for harnesses that are not Claude Code. The older
   `$FR_SHIPPED_WORKFLOWS_DIR` works only before fr 9.2, with a notice that names the new
   variable. From 9.2 it makes the command exit 2 and name `$FR_SHIPPED_DEFAULTS_DIR`.
3. The copy inside the installed `fr` package, in `fr/defaults/workflows/`.
4. The Claude Code plugin clone under
   `~/.claude/plugins/marketplaces/derio-net--super-fr/plugins/super-fr/defaults/workflows/`.

The package copy outranks the plugin clone on purpose: it ships with the `fr` that runs the
shape. So if you upgrade `fr` and do not run the installer again, you cannot be left on a
stale shape.
It is also why `fr run start fr-goal` works on a machine with no plugin clone at all.
`fr workflow check --all` exits non-zero when no shape is found anywhere, because "nothing
installed" is a broken installation, not a clean result.

To change a shape for one repo, copy the shipped file to `.fr/workflows/` in the
configuration space and edit it. Under quiet and stealth that is a pull request to the
configuration branch. Under `repo` it is a change in the product checkout. Run
`fr workflow check <name>` before you rely on it.

Before fr 9.2, a repo may still keep its override in the product checkout, at
`docs/superpowers/workflows/`. <!-- fr-paths-fallback -->
That is the `repo` layout from before the artifact root was renamed. The override stays
there until `fr migrate artifacts --yes` moves it.
Each command prints a notice until then. From fr 9.2 the command exits 2 and names
`fr migrate artifacts --yes`.

Under `quiet` and `stealth`, a shape can run commands, so it is executable configuration.
The normal authority is an enforced pull-request rule on the configuration branch.
When fr confirms that a repo override lacks authority, it uses the shipped shape
of the same name. A shell command cannot be pointed at the
authorized tip. So under these two placements, fr
refuses a `cli` step whose `run:` holds a `.fr/` path. The command exits with code 2 and
names the step and the path, before it runs anything.
[Isolation](../explainers/fr-isolation.md) explains the protection rule.

## Disabled shapes

A repo can remove a shape from use. Put its name in `workflows.disabled` in `.fr/settings.yaml`,
in the configuration space (on `fr-config` under quiet). This key needs `schema: 3`:

```yaml
schema: 3
workflows:
  disabled: [fr-goal-light]
```

Then `fr run start`, a brainstorm record's `shape:` rebind and `fr run adopt` refuse that shape.
The adopt that `fr migrate artifacts` does is also refused. The refusal names
`workflows.disabled` and the shapes that you can still use. Under `stealth` the check reads the
settings of the tracking repo, so it runs in the workspace.

A run that started before the shape was disabled continues. `fr run advance`, `fr run resolve`
and `fr run reshape` do not refuse it. `fr run adopt --supersede` of that run is allowed when the
new run uses the same shape. `fr settings check` refuses a name that no shape has, and a list
that disables all shapes.

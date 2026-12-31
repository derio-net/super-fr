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
delivery. A pre-merge operation holds the merge instead. A row the fix adds that a person
walks before the merge needs an op that names it, or a reason: the `debug` resolve refuses
the declaration without one. After merge, each required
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
A delivered run is `complete` once its cursor is the pushed one. Any checkout that
can read the cursor says so. Under stealth that is a workspace that names the
tracking repository.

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
Use `fr run reshape <id> --reopen-debug` when the declaration of a debug fix changes, or when
the fix changes after its review is done. It previews reopening the declaration, the review and
the delivery together. It also reopens a delivered fix while its PR is open, for a head that
moved after delivery. While a review is still open, the fix of its finding goes to
`fr run fix-check` instead ([below](#when-a-review-finds-a-defect)).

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
does not change that. The log must also show a pass. A pytest or unittest summary
must count at least one passed test. A log with no such summary must end in the
suite's own `exit=0`. A collect-only run, or one in which nothing passed, is refused.

CI proof follows one of two contracts. fr records which one in the witness, and checks the
proof again by that contract when it reuses it or recovers an interrupted publication.

- **Current base.** CI must cover the pushed code and the open PR's current base. This is
  the rule everywhere the second contract does not apply.
- **Queue-verified delivery.** The PR is a batch branch that targets the default branch, and fr
  reads all of these as true now: the `queue:` block of `.fr/triage.yaml`, in the repo's
  configuration space, runs CI on combinations and lands by push; the queue has no
  configuration refusal; the default branch's active rulesets require every gate check under
  the strict policy and block force-pushes; each ruleset that supplies one of those rules shows
  an empty bypass list; and no rule requires a forge merge queue. The configuration space is
  the default branch under `repo`, `fr-config` under quiet and the tracking repo's
  configuration branch under stealth. Under quiet and stealth the block counts only while the
  forge enforces a pull-request rule on that branch; quiet also accepts a current [owner
  grant](../merge-protection.md#trust-one-quiet-configuration-commit). Then CI proves the
  unchanged PR head against the base it tested, which must still be in the target branch's
  history but need not be its tip. The merge queue tests the combination that lands. A main
  that only moved forward causes no refusal, new CI run, merge or redelivery. The evidence
  still falls when the head, the tree, the PR, its target, the gate set or a gate run changes,
  when the PR conflicts, when the target no longer contains the tested base, or when one of the
  conditions above stops being true. The witness says `landing=queue` and names the tested
  base, and the PR body says the queue verifies the combination that lands. A local full-suite
  log is bound to the newest target commit its tree contains.

For queue-verified delivery, fr reads the tested base from the merge commit the gate's run
tested, never from the base the forge reports. (The current-base contract also requires the
reported base to be the new one.) On GitHub each gate check's job prints that commit on
pull-request runs, as this repo's `ci-ok` does:

```sh
echo "::notice title=fr-tested-merge::$GITHUB_SHA"
```

Without the notice, fr accepts the merge commit it recorded for this return, or the live merge
ref, only when every gate run started after that commit was written. The account fr reads
rulesets with must be able to see their bypass lists, which GitHub shows only to one that may
edit the ruleset: a hidden list is not proven empty, and fr names that fact. A fact that is
false, hidden or unreadable keeps the current-base contract for new proof, and fr says which.
Proof already recorded as `landing=queue` does not change contract: fr refuses it when it
reuses or recovers it, even if the target never moved, and the driver holds a delivered batch
that relies on it. Restore the condition, or deliver again with fresh proof. A read that failed
for now decides nothing: the return stays pending with exit 75.

If the checks are pending, exit 75 keeps the ticket: retry that same return after
they finish. For a deferred draft use `fr pr request-ci` when ready. A missing,
cancelled or failed gate is not proof. After a fix, obtain fresh proof rather than reusing
the old result. Merge the target branch only for a named blocker: a conflict, an upstream fix
the PR needs, or an integration failure that needs a change in the PR. Being behind is none,
and a merge changes the revision, which then needs its own checks. A stealth phase needs local
proof before delivery; do not publish early to get CI.

When the base moves under the current-base contract, the old CI result no longer counts, but
the PR's code need not change. Fetch the base, then give a full-suite log of the unchanged
code (`tests: <log>`). It does not depend on what the forge reports.

`tests: ci` works only from a newer pull-request run that tested the new base and that the
forge also reports with the new base. Re-running the old run does not help, because it keeps the
merge commit it first tested. A new push may not help either: GitHub can go on reporting the old
base. Closing and reopening the PR may refresh it, but GitHub does not promise that.

A run that has already delivered needs its `deliver` step reopened first. For a run with a
plan use `fr run adopt <plan> --supersede --pr <url> --yes`, with `--workflow <shape>` when it
is not `fr-goal`. For a debug run use `fr run reshape <run-id> --reopen-debug --yes`: it also
reopens the declaration and the review, so review the fix again before you deliver.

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
items, the rows a person walks before the merge (each needs an op or a written reason, for a
planned and a debug run alike), the PR body and the exit guard. It runs before the label sync. Only the check for emits that were not given
comes after it. It reads the
conflict state and the CI state of the PR under the `git.settle` modes, and it does not
wait. Under `fix`, a failing state refuses the resolve. A state that is not known yet
stops the resolve with exit 75, and the cursor does not change. Run `fr pr settle --wait
<seconds>`, then resolve again. The witness is `off` when both keys are `off`, and
`managed` on a branch that the wave driver owns. It is `merged` when the run's PR has
merged and no other PR is open. When the origin remote is a local path or a `file://`
URL, no forge can answer, so the witness records `unsupported` and refuses nothing.

## When a review finds a defect

This holds for the phase review (`review-phase`), the lens review (`lens-review`) and
fr-debugging's `review`. The review stays open while its findings are fixed. Only the fix is
read again, in a **fix check**.

1. Fix the finding.
2. Commit the fix.
3. Open a round with the command below, for the ids that the fix is for.
4. Give the text in the printed brief to a checker, word for word.
5. Return the review as usual when the checker has answered.

```bash
fr run fix-check <run-id> --step <step> [--item phase/<n>] \
    --ticket <t> --revision <r> --fixes <ids>
```

The ticket and the revision are those of the review. The command refuses uncommitted code. It
also refuses an id that no reviewer or checker of this review returned.

**What the checker does.** The checker reads only the change since the last checked commit. It
ends its return with a `fix-check` block. For each named finding, the block says `fixed` or
`open`, and which changed files belong to it. A `review-findings` block holds anything new, under
the next free id that the brief names.

**Who counts.** The brief says it before you dispatch. Most checkers must be fresh agents,
dispatched after the round opened. On Claude Code and omp, fr can read a resume. There you may
resume a reviewer or an earlier checker of the same review, on two conditions:

- it did nothing after its last answer;
- since the review opened, it made only calls that fr knows to be read-only.

A reviewer that ran a test or a script no longer counts. The agent that wrote the fix never
counts.

**What fr makes of the answer.** fr reads the checker's return at the next round or at the
resolve. It records a finding as fixed only when a checker said so.

- **A `review-findings` block that fr cannot parse:** fr names it, and refuses another round over
  the same commits. That checker must give its whole answer again. If you cannot resume it,
  abandon and reissue the review.
- **A changed file given to no finding:** this voids the review. When the checker only forgot
  the file, send it back to the round for a corrected answer. When the change also fixes a finding
  the round did not name, open a round that names that one too; fr prints the command. Otherwise
  take the change back, or abandon and reissue the review.
- **A changed file called unrelated:** when fr can read the block and `unrelated:` names the file,
  this voids the review. When fr cannot tell which file is meant, or cannot read the block, the
  round is held. Both are a warning, see below.

The value of `unrelated:` is on its line, or on the lines after it:

- after an empty `unrelated:`, one path or a comma-separated list per line, with or without a
  list dash;
- after `unrelated: none`, list items only.

It ends at a line with a `|` and at the next `from:`, `to:` or `unrelated:`.

The word "unrelated" belongs only on that line. Anywhere else in a block that is no valid answer,
it holds the round. A block that fr cannot parse is no valid answer. Neither is one that leaves out
a commit of the round or misspells it. A block that fr cannot parse is
about this round when it names the last commit of the round. Without that commit, it is about
another round when its `from:`, `to:` or `commits:` line, or a range, names another commit. Then it
does not hold this round.

A changed file whose path holds the word, such as `src/unrelated.py`, does not hold the round.
Write it as the brief lists it. The brief uses double quotes where the bare name could be read as
words, as in `"src/my unrelated file.py"`.

A warning stands until one of these happens:

- the same checker gives a valid answer to the round;
- the change is taken back;
- the review is reissued.

A newer answer of that checker does not take it back when it is malformed or about another commit.
Another checker's answer does not take it back either. fr reads warnings from the checker's
transcript. When that is lost, the warning is lost too. For a checker that warned of nothing, its
newest answer decides.

One case is different. The checker may call a file unrelated because the round did not name the
finding that the file fixes. When that voids the review, fr prints the command for a round that
names it too. In that round a checker judges every file again. fr does not offer this for a round
that is only held. It also does not offer it when another checker's warning holds the round, or
when the change holds a merge commit.

fr must be able to read the checker's return. On Hermes, and wherever fr can read no session
of the review, `fr run fix-check` is refused. Changed code then needs a whole new review:
abandon and reissue it.

A review takes **at most 3 rounds**. A fix check is a round, and so is a whole review that
is issued again over changed code. At the limit, fr writes nothing and asks the operator once,
with a request id. The limit is reached in two cases:

- someone asks for a fourth round;
- the review is resolved with `in` findings still open after the third round.

The operator has two answers:

- `Mark follow-ups <id>`: the findings the question lists are recorded out of scope as the
  operator's decision, and `deliver` accepts them ([what happens to them
  next](#what-happens-to-a-marked-finding)). A change made since the last check is
  taken back first.
- `One more round <id>`: one more round, after which what is still open is marked.

The orchestrator asks the question with its harness's question tool and then runs the same
command again. Where fr cannot read the session, one more round goes ahead once, with a
warning, and nothing is marked. After that round the review stays held until the operator
answers in a session that fr can read.

**A review that is abandoned or issued again keeps what it found.** `fr run claim …
--abandoned` does this, and so does `fr run advance --redispatch`. fr writes every finding that
the reviewers and checkers returned into the review's journal. It does so in the commit that
moves the cursor.
A finding is kept as fixed when a check said so, and as open otherwise. It keeps the link that
its reviewer gave it. fr says what it did in these cases:

- **A findings block that fr cannot parse** is kept whole, as one open finding that quotes it.
- **Two findings under one id** are both kept. The second gets the next free id.
- **A closed finding that came back** under its old id, in the same words, is kept open. It gets
  the next free id and a link to the old one.
- **A return or a block that fr cannot read:** fr also keeps the findings of the draft step
  record, all open.
- **A draft or a journal that does not parse:** fr names the file and the error, and abandons
  nothing.

**An id is never used twice.** Each brief gives the next free id. fr refuses a returned id that
an earlier finding holds, and names a free one. The reviewer then gives its whole answer again,
with that finding in the same words under the free id.

**The new reviewer answers the earlier findings.** The new brief lists them with their states.
The reviewer answers each open one. It also answers each one that was recorded fixed since the
first review with no word from a checker or reviewer. It has two ways to answer:

- a line in a `prior-findings` block, `<id> | fixed | <evidence>`;
- a new id whose summary ends `(same as <id>)`.

That link goes into the journal as `same-as`. fr then counts the two as one finding, with the
state of the newer one. The gates, the pull request and close-out all do so. Only the record of
that review may hold the link, and only as the reviewer returned it.

On Hermes, for example, fr can read no return at all. There the record of the reissued review
says what became of an earlier finding. fr then notes `unobserved=reviewer-return`. A link is refused
there. In a lens review, a finding whose lens has left the set goes to the reviewer of one
remaining lens. With no lens left, fr refuses while such a finding is open and names the lens to
add again.

These need the run cursor at version 15, the journal at 7 and the step record at 15. Each
hop only moves the stamp. A review that is held while fr is upgraded stays valid. Its ticket
does not see the stamp of the journal, spec or plan that it was issued over.

### What happens to a marked finding?

A finding you marked stays in the review's journal as a known open defect. Whether anyone else
sees it depends on the repo's settings:

- **The pull request** lists it under `forge.pr_body: full`. Under `minimal`, which stealth
  always uses, only the body that fr keeps with the run's records lists it.
- **An issue** is filed only where fr files issues. Under stealth, with `forge.issues` or
  `forge.labels` `off`, or with `tracking: none`, no issue is filed.
- **Under quiet**, `fr closeout feature` files each one.
- **Under `repo`**, `fr archive` files only the ids given to `--issues`. The close-out brief
  (`fr pickup --run <id>`, or `--branch <branch>`) prints the command with those ids. Without
  `--issues`, `fr archive` asks at a terminal, and elsewhere files nothing.

## The run's own leftovers

A leftover is a finding that the run moved out of scope without your answer. It is a
reviewer's `in` finding, or a note of the run itself, that a record resolved `out-of-scope`.
The run must fix it, or you must let it stand (`answered_by: operator` on its out-of-scope
record). Letting it stand needs a session fr can read; without one, fr refuses the claim
([What a session can prove](../explainers/01-fr-goal.md#what-a-session-can-prove)). Where fr
files issues, a finding you let stand also needs a tracking issue before `deliver` passes. A
finding you marked at a review's limit does not: it
[waits for close-out](#what-happens-to-a-marked-finding). The
reviewer ids are `p<N>-r<k>`, `d-r<k>`, `s<k>` and `l-<lens>-r<k>`. A note of the run uses
another id. fr refuses a reviewer id that no reviewer returned.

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
`Grow` with a note, and it refuses `Hand off`. While a variable moves the session store, it
refuses both. The request id is for one set of leftovers. If the set changes, fr asks again
with a new id.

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

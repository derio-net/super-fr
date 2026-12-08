---
title: "fr-devops-gate: When Merging Is Not the End"
date: 2026-11-11
draft: false
tldr: |
  Some changes need a human to do something outside the code: create a key, rotate a
  token, restart a service. fr-devops-gate is the one command that sequences those
  operations around the merge and records what happened. It refuses to skip a stage.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-devops-gate/SKILL.md
  - packages/fr/src/fr/ops/gate.py
  - packages/fr/src/fr/commands/ops_gate_cmd.py
  - packages/fr/src/fr/commands/gate_cmd.py
  - packages/fr/src/fr/run/dod.py
  - packages/fr/src/fr/commands/dod_cmd.py
reviewed: 2026-12-08 metadata-off-product-branch review p9-r1 to p9-r4, the code PR is a draft and a carried head is not carried again; 2026-12-08 metadata-off-product-branch R8a phase 9, under quiet and stealth an op's product change goes out as the ops branch's code PR before the close-out; 2026-12-08 metadata-off-product-branch review p8-r2, p8-r3, outcomes after the merge go to the ledger root, and a held close-out exits 1; 2026-12-08 metadata-off-product-branch R8, R8a, R9 phase 8, under quiet and stealth the last walker runs `fr closeout feature` after it pushes its evidence, and a held close-out leaves the walk to run again; 2026-12-08 `fr gate pass` finds the run of another feature through the artifact view, still true; 2026-12-01 lens l-docs-accuracy-r1, the gate asks before its first write whose setting asks (under git.pr ask alone, the housekeeping PR after the pushes); 2026-12-01 under git.push or git.pr ask the gate asks once, at its first push, naming the ops branch push and the housekeeping PR (push-settings-gate R7); 2026-12-01 quiet gate workspaces may be devcontainers, stealth ones never; the lock limit across a container boundary stated (review p5b-r2); 2026-12-01 a gate workspace may be a devcontainer that mounts the artifact checkout at its host path (R13a); 2026-12-01 the update fast-forwards to the commit it compared, earlier evidence can reach the remote sooner and holds only fr evidence (review p5-r3, p5-r4); 2026-12-01 a section on quiet and stealth - evidence on the artifact branch, the pin and its limit, no housekeeping PR, refresh and trust (gate-blockers-shared R8, R14-R16); 2026-12-01 still true; under quiet and stealth `fr ops gate` finds the run in the feature's artifact space and previews only, `--yes` refusing until R14 (gate-blockers-shared R11-R13); 2026-12-01 stage 3 push-window clause, a label stage 6 has not recorded is re-checked (gate-blockers-shared review p2-r1, p2-r6); 2026-12-01 stage 3 refuses once a push is recorded and a pass label alone no longer marks stage 6 done (gate-blockers-shared R6, R9); 2026-12-01 still true after gate-blockers-shared, only a docstring of gate_cmd.py changed; 2026-11-30 lens review - a held archive's housekeeping PR says the archive is held; 2026-11-30 gate instances - stages 4-6 per devops instance, 7 per tester instance, the hand-off to `fr tester gate`, `fr gate pass --gate <instance>` and the order refusal (tester-gate-walker R2-R8, R22); 2026-11-29 the release and post-merge labels and their markers count only from an account with write permission, never a bot account (release-app-hardening-2 R1-R3); 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage's final line that read it (ops-gate-truth R17-R20); 2026-11-28 inside the stage the PR head's walks and statuses never discharge a row, stage 6 stops before the pass while anything is owed and prints one walk command per owed harness, stage 7 passes with --run (phase 2 review); 2026-11-28 the stage walks the rows the devops gate owns (a step's rows pointer, a row question at stage 5, the owed list and the row commands at stage 6, the tester list at stage 7, a held archive at stage 8, ops-gate-truth R7-R16); 2026-11-28 a Test Plan change at stage 6 or 7 goes back to stage 5; 2026-11-27 stages 4 to 7 first bring a stale ops workspace up to date with the default branch (a confirmed merge, never a rebase); 2026-11-25 under quiet and stealth the gate reads `.fr/triage.yaml` and `.fr/ops.yaml` at the configuration branch's fetched tip and needs its protection for a `queue:` (S1 R7); 2026-11-24 still true after ci-economy phase 1 (a cancelled check now reads as pending, never failing, in every check reader; 2026-11-23 still true; 2026-11-21 stage 4 needs a marker comment beside the label; 2026-11-20 stage 2 releases the PR to the merge queue by label and merges nothing, stage 4 lifts the queue's barrier (wave merge queue R26); 2026-11-19 still true after a failed forge read of the default branch became a named refusal (batch consumer-followups, gh#1554); 2026-11-15 stage 4 records a live-DONE op; merged-in entries never close a reopened op; an existing pass is re-checked after a restart; a no-op merge that still differs stops (phase 1 review); changed ops are trusted again and reopened, and a refresh after stage 4 goes back to stage 4 (ops-gate-truth R1-R6, gh#1617); no claim here names how a cancelled check is read); the Python 3.14 floor reformats covered code (unparenthesised `except A, B:`, PEP 695 generics), syntax only (#1589); stage 7 passes a gate:tester nothing owns; pickup reports a finished stage (batch gate-truth); 2026-12-05 still true; fr gate pass without --run matches a cursor on its branch first, refuses a Test Plan instance error, and an unreadable journal holds an item as journal unreadable (batch gate-truth-2); 2026-11-30 still true; the stage's outcome and its printed recovery command record without discharging an owed entry, as before (closeout-across-release R7, lens review); 2026-12-01 lens l-docs-accuracy-r1, the gate asks before its first write whose setting asks (under git.pr ask alone, the housekeeping PR after the pushes); 2026-12-01 under git.push or git.pr ask the gate asks once, at its first push, naming the ops branch push and the housekeeping PR (push-settings-gate R7); 2026-12-01 quiet gate workspaces may be devcontainers, stealth ones never; the lock limit across a container boundary stated (review p5b-r2); 2026-12-01 a gate workspace may be a devcontainer that mounts the artifact checkout at its host path (R13a); 2026-12-01 the update fast-forwards to the commit it compared, earlier evidence can reach the remote sooner and holds only fr evidence (review p5-r3, p5-r4); 2026-12-01 a section on quiet and stealth - evidence on the artifact branch, the pin and its limit, no housekeeping PR, refresh and trust (gate-blockers-shared R8, R14-R16); 2026-12-01 still true; under quiet and stealth `fr ops gate` finds the run in the feature's artifact space and previews only, `--yes` refusing until R14 (gate-blockers-shared R11-R13); 2026-12-01 stage 3 push-window clause, a label stage 6 has not recorded is re-checked (gate-blockers-shared review p2-r1, p2-r6); 2026-12-01 stage 3 refuses once a push is recorded and a pass label alone no longer marks stage 6 done (gate-blockers-shared R6, R9); 2026-12-01 still true after gate-blockers-shared, only a docstring of gate_cmd.py changed; 2026-11-30 lens review - a held archive's housekeeping PR says the archive is held; 2026-11-30 gate instances - stages 4-6 per devops instance, 7 per tester instance, the hand-off to `fr tester gate`, `fr gate pass --gate <instance>` and the order refusal (tester-gate-walker R2-R8, R22); 2026-11-29 the release and post-merge labels and their markers count only from an account with write permission, never a bot account (release-app-hardening-2 R1-R3); 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage's final line that read it (ops-gate-truth R17-R20); 2026-11-28 inside the stage the PR head's walks and statuses never discharge a row, stage 6 stops before the pass while anything is owed and prints one walk command per owed harness, stage 7 passes with --run (phase 2 review); 2026-11-28 the stage walks the rows the devops gate owns (a step's rows pointer, a row question at stage 5, the owed list and the row commands at stage 6, the tester list at stage 7, a held archive at stage 8, ops-gate-truth R7-R16); 2026-11-28 a Test Plan change at stage 6 or 7 goes back to stage 5; 2026-11-27 stages 4 to 7 first bring a stale ops workspace up to date with the default branch (a confirmed merge, never a rebase); 2026-11-25 under quiet and stealth the gate reads `.fr/triage.yaml` and `.fr/ops.yaml` at the configuration branch's fetched tip and needs its protection for a `queue:` (S1 R7); 2026-11-24 still true after ci-economy phase 1 (a cancelled check now reads as pending, never failing, in every check reader; 2026-11-23 still true; 2026-11-21 stage 4 needs a marker comment beside the label; 2026-11-20 stage 2 releases the PR to the merge queue by label and merges nothing, stage 4 lifts the queue's barrier (wave merge queue R26); 2026-11-19 still true after a failed forge read of the default branch became a named refusal (batch consumer-followups, gh#1554); 2026-11-15 stage 4 records a live-DONE op; merged-in entries never close a reopened op; an existing pass is re-checked after a restart; a no-op merge that still differs stops (phase 1 review); changed ops are trusted again and reopened, and a refresh after stage 4 goes back to stage 4 (ops-gate-truth R1-R6, gh#1617); no claim here names how a cancelled check is read); the Python 3.14 floor reformats covered code (unparenthesised `except A, B:`, PEP 695 generics), syntax only (#1589); stage 7 passes a gate:tester nothing owns; pickup reports a finished stage (batch gate-truth)
---

## Why can a delivered PR still have work left?

The DevOps stage is one of two post-merge gates. [Exit gates](fr-exit-gates.md) explains how a run gets a gate and how gates hold the release.

Most runs end when the pull request is open and reviewed. A run whose plan carries
**manual operations** does not. Maybe the deploy key must exist before CI can pass. Or
someone must rotate a secret the minute the new code lands. Left as prose in a PR
description, those steps get done late, in the wrong order, or not at all. And nobody can
tell afterwards which happened.

fr turns each such operation into a typed record, an **op**. An op has a probe that says
whether it is done and, usually, a command that does it (the format is in the
[fr ops guide](../ops.md)). The `devops` gate holds a run that carries ops, or whose spec
declares `gate: devops`: delivery does not finish its work. **The DevOps stage** is what
finishes it, and you run it as one command.

You reach for it in these cases:

- `fr pickup --run <id>` prints a DevOps brief.
- The pull request carries the label `gate:devops`.
- You want to apply a PR's operations and release it to the merge queue.

## A worked example

The run id comes from the brief. Start with a preview, which changes nothing:

```bash
fr ops gate --run 2026-11-11-add-webhook-limiter
```

It lists the eight stages and where this run is. When that looks right:

```bash
fr ops gate --run 2026-11-11-add-webhook-limiter --yes
```

It works through the stages below. At the first failure it stops and names the stage. It
is always safe to stop: run the same command again, and it resumes at the first stage
with no record. Even with `--yes`, the release asks its own question. Read it. The PR number
and head must be the ones you reviewed, and the pre-merge state must list every pre-merge
op as closed. The stage does not merge. It adds a label, and the merge queue lands the PR
(next section).

The command runs on your machine, at a terminal, from a checkout that holds the run. It
refuses non-interactive contexts, so a delivering agent cannot run it. You type it, or you
watch an agent type it in your terminal. It needs a profile declared `ops: true`. Write one on a new branch cut from the
default branch, with `fr init scaffold --ops --profile <name> --purpose "<one line>"`.
Land it by its own pull request, so it does not ride the feature pull request
(see [fr-init](fr-init.md)).

## What are the eight stages?

| Stage | What happens |
|---|---|
| 1 | Refuses an ops gap. Brings up the ops workspace `chore/ops-<slug>` on the ops profile. Asks you to trust the op set if it changed. Then runs pre-merge status and applies each open op after its own confirmation |
| 2 | Adds the label `fr-queue:release` to the PR, only with no open pre-merge op, green required checks and the head stage 1 verified. If the label is already there but an account without write permission added it, the stage removes it and adds it again itself. It merges nothing. The run stops until the forge reads the PR as merged |
| 3 | Verifies the merge, rebases the ops branch onto the default branch, and runs every op's `ready:` probe |
| 4 | Post-merge status and apply, for the ops of the instance being walked. An op whose check already passes is still recorded, so stage 6 can count it. On the first devops instance, it then adds the label `fr-queue:postmerge-done`, or removes and adds it again when an account without write permission added it |
| 5 | Probes each Test Plan step of the instance that points at an op, asks you about the rest, and records the outcomes. Then asks you about each devops row of the instance that is not walked |
| 6 | Lists what the devops instance still owes and stops while anything is owed. Otherwise it runs `fr gate pass --gate <instance> --run <id>` from the ops workspace (`<instance>` is `devops` when the spec declares no environment) |
| 7 | For each tester instance, keeps its `gate:<instance>` label, lists the steps and rows the Tester gate owns there and names `fr tester gate --run <id>`, or passes the instance when it owns nothing |
| 8 | `fr archive --branch <feature>`, then opens the ops branch as the housekeeping PR. It says `archive held` when the archive held the plan. While a tester instance is still held, it only pushes the ops branch: the walker that passes the last instance archives |

fr records each stage's completion in a state directory outside every checkout. By
default that is `~/.local/state/fr/ops-gate/`. fr commits pre-merge evidence only to the
ops branch, never to the PR head, so the reviewed head and its checks stay valid. Stage 2
is done only when the forge reads the PR as merged. fr never records it. A repo with no
`queue:` in `.fr/triage.yaml` has no merge queue: stage 2 says so, and you merge the PR by
hand. A PR you merged by hand counts as stage 2 done. Under the quiet and stealth placements
that file is on the configuration branch. The gate releases to a `queue:` there only while
the forge enforces a pull-request rule on that branch, and refuses otherwise.

When the repo sets `git.push: ask` or `git.pr: ask`, the gate asks you once, before its
first write whose setting is `ask`. Under `git.push: ask` that is its first push of the ops
branch. Under `git.pr: ask` alone it is the housekeeping PR, so the ops-branch pushes come
first and are not asked about. The question names the push and the housekeeping PR. A yes
covers every later write of the same run of the command; a no stops the stage before that
write, and running the command again asks again.

## What if the default branch moves after the merge?

Stage 3 moves the ops workspace onto the default branch once. A fix can land on the default
branch after that, for example a corrected op. Without a check, a rerun of a failed stage would
still apply the old op, and the old trust grant would still match it. So stages 4, 5, 6 and 7
first compare the ops workspace with `origin/<default>`, every time they run. They compare two
things: each op of the run's plan, on its whole definition, and the run's Test Plan steps.

When both match, the stage goes on and says nothing. When something differs, the stage names
each op added, removed or changed, and says whether the Test Plan changed. Then it asks you to
confirm, even under `--yes`. If you say no, the stage stops and nothing changes. If you say
yes, fr commits the stage records in the workspace, merges the default branch into the ops
branch and pushes it. It merges the exact commit it compared, which the question names, so
a push to the default branch while you read the question changes nothing. A merge that conflicts is undone, and the stage names the files and the
commands to merge by hand.

The stage-3 rebase is the one rewrite of the ops branch, and it happens before the first
push. Stage 3 refuses once a push is on record, unless that push is the branch's head and already holds the merged PR head; stage 3 then finishes without a rebase. Every later update is a merge: fr merges and
never rebases here, because the ops branch is already pushed. A merge only adds
a commit on top, so the next push still matches the sha fr last pushed. A rebase would rewrite
the commits that hold your evidence.

After the merge, fr asks you to trust the op set again before any probe runs, so you see the
new commands. Each changed or added op is reopened: a closure recorded before the merge no
longer closes it. Only its live check, or evidence recorded after the merge, does. Journal entries that the merge
brings in from the default branch do not count either. If this happens at stage 5, 6 or 7,
the run goes back to stage 4 and applies those ops again before anything later runs. If only
the Test Plan changed at stage 6 or 7, the run goes back to stage 5 and asks about the steps
again. A `gate:devops-passed` label that stage 6 has not recorded counts only when nothing on
the updated workspace still holds the gate; otherwise stage 6 stops and names what holds it.
If the ops branch already has the commit and still differs from it, the stage stops and asks
you to fix it by hand. If the plan directory is not on the default branch, the stage stops and
names it.

## How does the merge queue land the PR?

The wave merge queue owns every merge of the repo. When stage 2 adds `fr-queue:release`, the
driver records the release at the diff that stage 2 verified, which stage 2 names in a marker
comment. A push after stage 2 is no release. Then it lands the PR as the last entry of its
push, after the entries ahead of it. It builds and tests the entries
behind it meanwhile, but lands nothing behind it. It waits until stage 4 adds
`fr-queue:postmerge-done` and a marker comment that a trusted author wrote; the label alone
lifts nothing. Both labels count only when the account that last added them holds write,
maintain or admin permission on the repo, and a marker counts only when such an account wrote
it. A label that a bot account added never counts. When a label does not count, the driver
says who added it and what permission they hold, and someone with write permission removes the
label and adds it again. After the PR lands, the driver adds a Needs-you entry that names
`fr ops gate --run <id>`. Run it again: it resumes at stage 3. If someone pushes to the PR
after the release, the diff changes, so fr removes the label. Run the command again to
release the new diff.

## What changes when a spec declares environments?

A spec can name its environments in order, with one line in `## Verification`:
`environments: staging, prod`. A Test Plan step then says which environment it belongs to,
for example `[devops@staging]` or `[tester@prod]`, and each post-merge gate becomes one
**instance** per environment, such as `gate:devops@staging`. A post-merge op takes an
`env:` of its own, so it belongs to one instance. Without `environments:`, nothing
changes: there is one `devops` and one `tester` gate.

The command then walks the instances in a fixed order: for each environment in turn, its
devops instance, then its tester instance. Stages 1, 2 and 3 run once. Stages 4, 5 and 6
run once for each devops instance, and stage 7 once for each tester instance. When a tester
instance comes before the next devops instance, the command stops with exit 0 and prints
`next: fr tester gate --run <id>`. That is a hand-off, not a failure. Walk it there, then
run `fr ops gate --run <id>` again: it resumes at the next devops instance. fr records each
instance's stages separately in the state directory, and the ops branch and its push lease
are shared with the tester walker.

`fr gate pass` refuses to pass an instance while an earlier one in this order is still held.
It names the command that walks the earlier one. See [the tester gate](../tester-gate.md)
for the walker and the order.

## Why must you trust the probes?

An op's `check:` is a shell command written in a pull request. To run it is to run code
from the repo. So `fr ops status` and the gate refuse to run any probe until you have
accepted that exact op set with `fr ops trust`. fr records trust in your own store outside
the repo, and only on the host. If the set changes, fr asks you again. fr refuses a PR
whose diff changes the ops profile itself before anything comes up: that PR has to merge
on its own first.

## How do you read what the stage tells you?

An op is OPEN when its `check:` exited non-zero; the reason is the check's last line.
Decide what the reason says before you confirm anything:

- **Simply not done yet** (a key absent, a secret unset): confirm the apply.
- **The check proves nothing**: `fr ops status --explain` shows what a vacuous probe looks
  like. Stop and fix the check in the plan.
- **CANNOT-VERIFY** (exit 127, an unreadable credential reference, a timeout): the
  environment is wrong, not the op. Fix the profile or identity, and never attest around it.
- **ESCALATE**: the condition the op guards against is already happening. Tell the owner
  before anything else.

## Should you attest, or write a check?

An op with no `check:` ends UNVERIFIABLE after its apply, and the gate asks for an
attestation: `fr ops attest <op> --note "<what you did and saw>"`. Run it at a terminal in
the ops workspace. An attestation is right only when no probe could tell, such as a click
in a UI with no API, or a phone call. If any command could read the result, write that
check instead. A check runs every time and catches drift; an attestation is a statement
about one moment. You cannot attest an op that has a `check:`.

## What happens to the Test Plan steps?

At stage 5, the stage probes each step that points at an op. A pass goes on record as
`ran`, with the check's evidence, and asks nothing. A failing probe shows its reason and
asks `retry`, `na <reason>` or `owed <why>`; it refuses `ran`. You walk a step with no
pointer yourself and answer `ran <evidence>`, `na <reason>` or `owed <why>`.

A step can also name the acceptance rows it proves, with `(rows: <id>, …)` after the
optional `(op: <id>)` pointer. When the step is recorded `ran`, fr records a passing walk on
each of those rows in the same commit. You are the walker of a step you walked: harness
`operator`, model `human`. A step whose probe passed is walked by the probe: harness
`fr-ops-probe`, model `op:<id>`. A row that the walk makes walk-verified moves to `walked`.

The devops gate owns rows too, not only ops and steps. After the steps, stage 5 asks you
about each devops row that is still not walked, unless a walk the stage wrote discharged it.
That includes a row whose step you answered `na`. Answer `ran <evidence>` to record your
walk, or `owed <why>` to set the row to `walk-owed`. Inside the stage, a walk or a row status
that the PR head carries never counts, for the same reason that the head's step outcomes do
not count: the PR controls the head, so its records prove nothing. A row is walked only when
each harness it owes has a latest passing walk that the head does not carry.

fr records an `owed` answer, but it does not close the step. So stage 6 refuses, and
prints the `fr closeout outcome` command to record the outcome once you have walked it.
Stage 6 first lists everything the devops gate still owes: ops, steps and rows, with the
head's records left out. While anything is owed, it stops without running `fr gate pass`.
It prints the commands that close each item: one `fr acceptance set-status --walk` for each
harness a row still owes. A `fr gate pass` that you run by hand judges the checkout as it is.
Steps the Tester gate owns keep `gate:tester` on the PR, and this stage does not walk
them. Rows that are not walked, and a spec that declares `gate: tester`, keep it too. When
the Tester gate owns nothing, stage 7 passes `gate:tester` for the run, so the release does not wait on
a gate that nobody owes. Stage 8 says `archived` only when the plan moved. `fr archive`
exits 0 when it holds a plan, for example over an unticked manual phase. Then stage 8 says
`archive held` with each reason, and still opens the housekeeping PR. The PR's description
then says the archive is held, and does not claim it.

## When is the stage complete?

Eight stages on record do not make the work done. A tester row can still wait for a walk,
and a held archive can still wait for a manual phase. So the last line of `fr ops gate`
reads the run's **Definition of Done**. fr derives it, and nobody writes it: it holds the
items of each post-merge gate, the plan's `[manual]` phases, and the open `owed` entries of
the run's journals. The stage says `the DevOps stage is complete` only when every item is
discharged. Otherwise it says `every stage ran; still owed:` and lists each owed item. Rerun
it, and it says the same, after `every stage is already done; nothing ran`. Owed items do
not change the exit code, because tester walks are owed by design after the stage. If the
Definition of Done cannot be read, the stage says so and exits 2.

`fr pickup --run` follows the same rule. Once all eight stages are on record, it does not
print the DevOps brief again. It says the stage is complete only when the Definition of Done
is discharged, and otherwise names what is still owed. Every brief ends with the Definition
of Done. To read it at any time, run `fr run dod <run-id>` on the host (add `--json` for a
script). It writes no file itself. Like every `fr run` command, fr may first migrate stale
files. It exits 0 when every item is discharged, 1 when one is owed, and 2 when it cannot
read the run, for example a plan the run recorded that is no longer there.

Inside the stage, the pull request's own records prove nothing here either. A walk, an
outcome, a resolved `owed` entry or a ticked manual phase that the PR head carries does not
discharge an item. Tick the phase or resolve the entry on the ops branch instead.

## What changes under quiet and stealth?

Under the quiet and stealth placements, fr keeps its own files off the product branches.
They live on an artifact branch instead: the `fr` branch for quiet, or a branch of a separate
tracking repo for stealth. The stage still runs the same eight stages. What changes is
where it reads and writes.

It finds the run by looking through every feature on the artifact branch. A stealth run
needs `--stealth <repo>@<branch>` to say which tracking repo to look in. The ops workspace is
brought up to act for the feature, so the `fr` commands run there write that feature's files.
Under quiet, that workspace can be a devcontainer or a host worktree. Either way it reads
the `fr` worktree at its host path: a devcontainer records the path when it is brought up
and mounts the worktree there, because inside the container fr cannot work the path out for
itself. A devcontainer brought up before this, with no recorded path, is refused inside the
container; take it down and run the stage again. Under stealth the workspace must be a host
worktree (`FR_ISOLATION_TARGET=worktree`) or an external one: every stealth commit is pushed
to the tracking repo straight away, and a container would need that repo's credentials. One
limit applies to a devcontainer: fr's own worktree lock does not reach across the container's
virtual machine to host processes, though git's own lock files still guard each git step.

The PR head is not the only evidence the stage must ignore. On the artifact branch, the
feature's own run may already have written step outcomes and walks. So stage 1 first records
the artifact branch's tip as the artifact pin, and anything the pin already holds counts for
nothing inside the stage. If stage 1 ran before the pin existed, `fr ops gate --run <id>
--artifact-pin <sha>` records it; fr accepts only the commit just before the stage's first
ledger entry. There is a limit, and it is worth knowing: the artifact branch has no
separate authors. The pin stops the feature run's own evidence from counting inside the
stage, but it does not stop someone who can write the artifact branch and forges a stage
ledger entry.

The evidence goes to the artifact branch, never to the ops branch. A stage starts only when
the feature's files there have nothing uncommitted, and it commits only the run's journals
and the feature's acceptance fragments. So nothing someone else left lying around becomes
gate evidence. From stage 3 on, the stage also pushes the artifact branch. Earlier evidence
can still reach the remote sooner: under quiet, any other feature's push of the shared `fr`
branch carries the commits of stages 1 and 2, and under stealth every commit pushes at once.
Either way those commits hold only fr evidence, never PR code. The ops branch is
never pushed, and stage 3 simply resets it to the default branch. The feature has already
merged, so its own files on the artifact branch stay as they were at the merge: each outcome
and walk the stage records goes to the feature's ledger root, `ledger/<feature>/`, which
every reader reads after them. Stage 8 closes the feature out as `fr closeout feature` does
and opens no housekeeping PR, because there is nothing on a product branch to land. If that
close-out is held, stage 8 stays open, `fr ops gate` exits 1 and names each held step and
the command that records it, and a rerun tries again.

An op can still change the product itself: a deploy that rewrites a lock file, say. Such a
change belongs in the product, so it must reach a PR. Before stage 8 closes out, it looks
at what the ops branch's own commits changed that the default branch does not have yet. If
there is anything, it pushes the ops branch and opens it as an ordinary draft code PR,
holding only those files, and asking first when your `git.push` or `git.pr` setting says to.
If there is nothing, it pushes nothing. Your host remembers the head that PR carried, so a
later run carries only newer commits and never reopens a change that has already merged. It stops instead of closing out when the ops workspace
has files nobody committed (fr never commits an op's leftovers for you: commit them on the
ops branch or remove them), when the ops branch carries an fr file, when a remote ops
branch exists that fr did not push, or when the PR cannot be opened. Under stealth the push is checked first, as `fr push` checks it, and the PR's
title and description name nothing of fr. The close-out does not wait for the code PR to
merge: that PR goes through review and the merge queue like any other.

Two checks follow the ops to their new home. Before stages 4 to 7, the stage compares the
run's ops and Test Plan, as it last saw them, with the artifact branch's latest tip. If you
confirm a change, fr moves the artifact checkout forward to exactly the commit it compared
and records it; the pin stays where it is. If another fr command already moved the checkout
further, fr compares what it now holds, asks again when more changed, and records that.
The checkout is shared, so other fr commands can also move it between two refreshes; what
guards that is the trust check, which asks again whenever the plan or the ops config that
would run has changed. And the trust you grant covers the plan directory's files and the
configuration branch's `.fr/ops.yaml`. Every `fr ops` call names that one plan directory, so
what you trusted is what runs. Change either, and the stage asks for trust again.

## What does the stage never do?

- It never runs a probe of an untrusted op set.
- It never pushes to the PR head, and never releases a head it did not verify. It never
  calls a merge: the queue lands the PR.
- It never skips a failed stage.
- It refuses a PR based on a branch other than the forge's default, or one that touches
  the archived journals.

## What can it not do?

- It cannot make an op safe. It shows `undo:` and `side_effects:` at confirmation. A
  mutating op also needs `--yes-mutating` when there is no terminal.
- On a forge fr cannot label through, stage 2 stops and names the label to add by hand.
  Add it, then run the command again.
- `gate:tester` and `gate:devops` are separate. Passing one does not pass the other.
- The repo's settings (`fr settings show`) can remove the stage entirely. Under
  `artifacts.gates: off`, fr computes, labels and holds no gate, so there is no DevOps
  stage. Under `forge.labels: off` there is no gate label to pass. Under
  `forge.comments: off`, `fr gate pass` swaps the label without a comment and closes no
  tracker. So record what passed the gate in the run's journal.

## Where do you go next?

- The [fr ops guide](../ops.md) is how to author an op.
- [The tester gate](../tester-gate.md) is the second walker: `fr tester gate`.
- [fr-acceptance](fr-acceptance.md) covers the rows and walks that also hold a merge's
  close-out.
- [fr-goal](01-fr-goal.md) is the run that produces the PR this stage finishes.

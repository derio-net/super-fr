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
---

<!-- site:illustration pendants -->

## Why can a delivered PR still have work left?

A fix without a plan can still declare manual operations. Read its
reviewed `followup` in the full record. For such a run, `fr ops gate`
serves only the pre-merge unit: preview `fr ops gate --run <id> --gate
ops-pre` without a terminal; the preview creates no workspace, runs no
probes and grants no trust. Any other unit is refused. After the merge,
work through one environment at a time, in the declared order. If it has
post-merge ops, run `fr ops apply <op> --run <id> --yes` in an ops
workspace for each one. Then, on the host, from the worktree of that
workspace, pass the instance with `fr gate pass --pr <n> --gate
ops-post[@<env>] --run <id>`. If it has tester steps, walk them next. Those ops wait until the PR merged at a head its ops-pre pass
covers and no PR that landed earlier still owes post-merge ops in the
same instance, by its label or its published obligations. Changes still need an operator at a terminal.

The DevOps stage is one of two post-merge gates. [Exit gates](fr-exit-gates.md) explains how a run gets a gate and how gates hold the release.

Most runs end when the pull request is open and reviewed. A run whose plan carries
**manual operations** does not. Maybe the deploy key must exist before CI can pass. Or
someone must rotate a secret the minute the new code lands. Left as prose in a PR
description, those steps get done late, in the wrong order, or not at all. And nobody can
tell afterwards which happened.

fr turns each such operation into a typed record, an **op**. An op has a probe that says
whether it is done and, usually, a command that does it (the format is in the
[fr ops guide](../ops.md)). Two gates hold a run that carries ops: `ops-pre` holds the
merge while a pre-merge op is open, and `ops-post` holds the close-out while a post-merge op
is, or when the spec declares `gate: ops-post`. They were one gate, `devops`, and a label
or file that still names it is read as `ops-post` (before the merge, as `ops-pre` too).
Delivery does not finish their work. **The DevOps stage** is what
finishes it, and you run it as one command.

You reach for it in these cases:

- `fr pickup --run <id>` prints a DevOps brief.
- The pull request carries the label `gate:ops-pre` or `gate:ops-post`.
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
default branch, with `fr init scaffold --ops --profile <name> --purpose "<one line>"`
(under quiet it prints the files for you to commit, see [the ops profile](../ops.md#the-ops-profile)).
Land it by its own pull request, so it does not ride the feature pull request
(see [fr-init](fr-init.md)).

## What are the eight stages?

The table describes the stages under the `repo` placement. Under quiet and stealth, stage
3 resets the ops branch instead of rebasing it, the evidence goes to the artifact branch,
and stage 8 closes the feature out there with no housekeeping PR (see "What changes under
quiet and stealth?" below).

| Stage | What happens |
|---|---|
| 1 | Refuses an ops gap. Brings up the ops workspace `chore/ops-<slug>` on the ops profile. When that branch is left from an earlier cut and the open PR's head moved, brings it to the head first: by a merge when the PR only gained commits, by a replay of the branch's own commits when the PR was rewritten. When it cannot, it stops and prints the commands to run by hand. Asks you to trust the op set if it changed. Then runs pre-merge status and applies each open op after its own confirmation |
| 2 | Passes `gate:ops-pre`: writes its marker comment and adds the label `gate:ops-pre-passed` to the PR, only with no open pre-merge op, a walk that counts for every row those ops name, green required checks and the head stage 1 verified. If the label is already there but an account without write permission added it, the stage removes it and adds it again itself. It merges nothing. Run alone (`--gate ops-pre`), the unit ends here. Otherwise the run stops until the forge reads the PR as merged |
| 3 | Verifies the merge, rebases the ops branch onto the default branch, and runs every op's `ready:` probe |
| 4 | Post-merge status and apply, for the ops of the instance being walked. An op whose check already passes is still recorded, so stage 6 can count it. It says nothing to the merge queue |
| 5 | Probes each Test Plan step of the instance that points at an op, asks you about the rest, and records the outcomes. Then asks you about each ops-post row of the instance that is not walked |
| 6 | Lists what the ops-post instance still owes and stops while anything is owed. Otherwise it runs `fr gate pass --gate <instance> --run <id>` from the ops workspace (`<instance>` is `ops-post` when the spec declares no environment) |
| 7 | For each tester instance, keeps its `gate:<instance>` label, lists the steps and rows the Tester gate owns there and names `fr tester gate --run <id>`, or passes the instance when it owns nothing |
| 8 | `fr archive --branch <feature>`, then opens the ops branch as the housekeeping PR. It says `archive held` when the archive held the plan. While a tester instance is still held, it only pushes the ops branch: the walker that passes the last instance archives |

fr records each stage's completion in a state directory outside every checkout. By
default that is `~/.local/state/fr/ops-gate/`. fr commits pre-merge evidence only to the
ops branch under `repo` (to the artifact branch under quiet and stealth), never to the PR
head, so the reviewed head and its checks stay valid. Stage 2
is done only when the forge reads the PR as merged. fr never records it. The merge queue
is declared by `queue:` in `.fr/triage.yaml`, in the repo's configuration space: on the
configuration branch under quiet and stealth, where the gate releases to it only while
the forge enforces a pull-request rule on that branch, and refuses otherwise. A repo with
no `queue:` has no merge queue: stage 2 says so, and you merge the PR by hand. The wave
driver serves only quiet and stealth repos, so under `repo` you merge by hand too. A PR
you merged by hand counts as stage 2 done.

When the repo sets `git.push: ask` or `git.pr: ask`, the gate asks you once, before its
first write whose setting is `ask`. Under `git.push: ask` that is its first push of the ops
branch. Under `git.pr: ask` alone it is, under `repo`, the housekeeping PR, so the
ops-branch pushes come first and are not asked about; under quiet and stealth there is no
housekeeping PR, and the only PR is stage 8's code PR, opened only when an op changed
product files. The question names the push and the PR. A yes
covers every later write of the same run of the command; a no stops the stage before that
write, and running the command again asks again.

## What if the default branch moves after the merge?

This section describes the `repo` placement. Under quiet and stealth the stages compare the
run's ops and Test Plan with the artifact branch instead (see "Two checks follow the ops to
their new home" below).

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

The stage-3 rebase is the one rewrite of the ops branch after the merge, and it happens before
the first push. Stage 3 refuses once a push is on record, unless that push is the branch's head and already holds the merged PR head; stage 3 then finishes without a rebase. Every later update is a merge: fr merges and
never rebases here, because the ops branch is already pushed. A merge only adds
a commit on top, so the next push still matches the sha fr last pushed. A rebase would rewrite
the commits that hold your evidence.

After the merge, fr asks you to trust the op set again before any probe runs, so you see the
new commands. Each changed or added op is reopened: a closure recorded before the merge no
longer closes it. Only its live check, or evidence recorded after the merge, does. Journal entries that the merge
brings in from the default branch do not count either. If this happens at stage 5, 6 or 7,
the run goes back to stage 4 and applies those ops again before anything later runs. If only
the Test Plan changed at stage 6 or 7, the run goes back to stage 5 and asks about the steps
again. A `gate:ops-post-passed` label that stage 6 has not recorded counts only when it counts
at all ([what a pass label needs](fr-exit-gates.md#what-a-pass-label-needs)) and nothing on
the updated workspace still holds the gate. If something still holds the gate, stage 6 stops
and names it. If only the label does not count, stage 6 passes the gate again.
If the ops branch already has the commit and still differs from it, the stage stops and asks
you to fix it by hand. If the plan directory is not on the default branch, the stage stops and
names it.

## How does the merge queue land the PR?

The wave merge queue owns every merge of the repo. When stage 2 adds `gate:ops-pre-passed`,
the driver records the pass at the diff that stage 2 verified, which stage 2 names in a marker
comment. A push after stage 2 is no pass. Then it lands the PR like any other entry. Post-merge
ops do not hold the queue: nothing waits behind the PR for them, and other PRs land while
they are open. Why? A train that waited for a person's post-merge work held every other PR of
the wave. The order that matters is between post-merge ops, and the post-merge unit keeps it
(it runs them in landing order). The label counts only when the account that last added it
holds write, maintain or admin permission on the repo, and a marker counts only when such an
account wrote it. An older `fr-queue:release` label with its marker counts as the same pass. A label that a bot account added never counts. When a label does not count, the driver
says who added it and what permission they hold, and someone with write permission removes the
label and adds it again. After the PR lands, the driver adds a Needs-you entry that names
`fr ops gate --run <id>`. Run it again: it resumes at stage 3. If someone pushes to the PR
after the pass, the diff changes, so fr removes the label. Run the command again to
pass the new diff.

## Why two units?

The work before the merge and the work after it are done at different times, often by
different people on different hosts. `fr ops gate --run <id> --yes --gate ops-pre` runs the
pre-merge ops and the pass, and stops. `fr ops gate --run <id> --yes --gate ops-post@prod`
runs the post-merge ops of one environment after the merge, from any host. It trusts only the
forge: the merged PR, its labels and the pass's marker. It never trusts another host's notes.
Labels never waive a check, because anyone who can triage can change them: whether the plan
has a pre-merge op is read from the plan, and a head this host verified still binds the merge.

## What changes when a spec declares environments?

A spec can name its environments in order, with one line in `## Verification`:
`environments: staging, prod`. A Test Plan step then says which environment it belongs to,
for example `[ops-post@staging]` or `[tester@prod]`, and each post-merge gate becomes one
**instance** per environment, such as `gate:ops-post@staging`. A post-merge op takes an
`env:` of its own, so it belongs to one instance. Without `environments:`, nothing
changes: there is one `ops-post` and one `tester` gate.

The command then walks the instances in a fixed order: for each environment in turn, its
ops-post instance, then its tester instance. Stages 1, 2 and 3 run once. Stages 4, 5 and 6
run once for each ops-post instance, and stage 7 once for each tester instance. When a tester
instance comes before the next ops-post instance, the command stops with exit 0 and prints
`next: fr tester gate --run <id>`. That is a hand-off, not a failure. Walk it there, then
run `fr ops gate --run <id>` again: it resumes at the next ops-post instance. fr records each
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

Some ops have `check: proof`. The plan says that only a person can tell whether they are
done, for example after a rehearsal. No probe runs for them, and they cannot be attested.
Record the proof instead: `fr ops prove <op> --note "<what you ran and saw>"`, at a
terminal in the ops workspace. Status then shows the op as DONE (proof), never as attested.

You do not have to work these commands out. When only you can close an op, the stage first runs
the ops that do not wait for it. Then it stops and prints what to do and the exact command
for each open op. Run that command, then run the stage again.

## What about a row a person walks before the merge?

A row on `client-live` or `prerelease` is walked by a person before the merge, so a
pre-merge op names it in `rows:` (or a written reason leaves it out). Closing that op is the
walk (the last one, when several ops name the row): the op's record and the row's walk go in one
commit. `ops-pre` passes only once every such row has a walk that counts. Under quiet and
stealth, neither the PR head nor the artifact pin may have carried it. Under `repo`, `fr ops`
must have made the walk and the op's record on the ops branch in this clone. So there, a walk
you record by hand does not count, and a proof made on another machine, or before this release,
is asked for again. A proof or an
attestation of such an op is bound to the PR head it was made on and to the op's text. After
a change to the product code, or to the op, the stage says why the record does not count and
prints the command that records it again. A clean merge of the default branch keeps the proof, and so does
a commit that only changes fr's own files.

An op corrected after `deliver` reaches the open PR with `fr ops publish --run <id>`, run in
the feature's workspace once the change is committed and pushed. It replaces the obligations
marker, holds the PR with `gate:ops-pre`, and takes off a `gate:ops-pre-passed` that no longer
covers the run. If it stops half-way, it says how the PR reads and you run it again. Under quiet,
the next `--gate ops-pre` asks you to trust the op again and runs it. Under `repo` the change
moved the PR head, so first cut the ops workspace again with the command the stage prints. Under
stealth `fr ops publish` refuses, and nothing is published. The [fr ops guide](../ops.md) has the whole loop.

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

The ops-post gate owns rows too, not only ops and steps. After the steps, stage 5 asks you
about each ops-post row that is still not walked, unless a walk the stage wrote discharged it.
That includes a row whose step you answered `na`. Answer `ran <evidence>` to record your
walk, or `owed <why>` to set the row to `walk-owed`. Inside the stage, a walk or a row status
that the PR head carries never counts, for the same reason that the head's step outcomes do
not count: the PR controls the head, so its records prove nothing. The same holds for an earlier
head of the PR that the stage knew. A row is walked only when
each harness it owes has a latest passing walk that none of those heads carries.

fr records an `owed` answer, but it does not close the step. So stage 6 refuses, and
prints the `fr closeout outcome` command to record the outcome once you have walked it.
Stage 6 first lists everything the ops-post gate still owes: ops, steps and rows, with the
head's records left out. While anything is owed, it stops without running `fr gate pass`.
It prints the commands that close each item: one `fr acceptance set-status --walk` for each
harness a row still owes. A `fr gate pass` that you run by hand judges the checkout as it is.
Steps the Tester gate owns keep `gate:tester` on the PR, and this stage does not walk
them. Rows that are not walked, and a spec that declares `gate: tester`, keep it too. When
the Tester gate owns nothing, stage 7 passes `gate:tester` for the run, so the release does not wait on
a gate that nobody owes. Under `repo`, stage 8 says `archived` only when the plan moved.
`fr archive` exits 0 when it holds a plan, for example over an unticked manual phase. Then
stage 8 says `archive held` with each reason, and still opens the housekeeping PR. The PR's
description then says the archive is held, and does not claim it. Under quiet and stealth a
held close-out keeps stage 8 open instead (below).

fr reads the steps from the run's spec and the operations from its plan. It looks in the
run's own feature first, then in every other one. If it cannot find one of them, or two other
features hold different versions, the stage stops and says so. It never treats a missing spec
as a spec with no steps, nor a missing plan as a plan with no operations.

## When is the stage complete?

Eight stages on record do not make the work done. A tester row can still wait for a walk,
and a held archive (under `repo`) can still wait for a manual phase. So the last line of `fr ops gate`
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
script). It writes no file itself. Like every `fr run` command but `fr run ready`, fr may
first migrate stale files. It exits 0 when every item is discharged, 1 when one is owed, and 2 when it cannot
read the run, for example a plan the run recorded that is no longer there.

Inside the stage, the pull request's own records prove nothing here either. A walk, an
outcome, a resolved `owed` entry or a ticked manual phase that the PR head, or an earlier head
the stage knew, carries does not discharge an item. Under `repo`, tick the phase or resolve the
entry on the ops branch instead. Under quiet and stealth only what was recorded on the artifact branch after the
artifact pin counts (below).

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
Either way those commits hold only fr evidence, never PR code. Until stage 8 the ops
branch is never pushed, and stage 3 simply resets it to the default branch. The feature has already
merged, so its own files on the artifact branch stay as they were at the merge: each outcome
and walk the stage records goes to the feature's `after-merge/` folder, which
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
further, fr compares what it now holds, asks again when more changed, and records that. Stage 2
does the same for the plan's pre-merge ops only, and a change you confirm there sends the unit
back to stage 1.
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
  the archived journals (`repo`'s archive).

## What can it not do?

- It cannot make an op safe. It shows `undo:` and `side_effects:` at confirmation. A
  mutating op also needs `--yes-mutating` when there is no terminal.
- On GitLab and Gitea, `--yes` stops before anything runs and names what fr cannot do there
  yet. On GitLab the preview works.
- `gate:tester` and `gate:ops-post` are separate. Passing one does not pass the other.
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

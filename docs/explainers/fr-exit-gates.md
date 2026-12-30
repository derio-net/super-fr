---
title: "Exit gates: Merged Is Not the Same as Done"
date: 2026-11-12
draft: false
tldr: |
  Some changes cannot be proved before they merge. fr gives each run an exit: the gates that
  say who must act on it afterwards. A gate is a label on the merged pull request, passed by
  a person, and while one is held, releases stay release candidates.
standalone: true
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/verification/exit.py
  - packages/fr/src/fr/gates.py
  - packages/fr/src/fr/commands/gate_cmd.py
  - scripts/release_forge.py
  - docs/verification-strategies.md
  - docs/exit-gates-release-walk.md
  - docs/gate-backfill.md
---

## What work cannot finish in the pull request?

A reviewed, green pull request proves what CI and a reviewer can see. It cannot prove that
the new release installs on a clean machine, that a feature works against the real service,
or that someone has rotated the secret the change needs. Only someone who is not the agent
that wrote the change can check those, and only **after** the merge.

fr makes that owed work visible instead of leaving it in a PR description. Every run has an
**exit**: the kinds of verification that apply to it, and the **gates** that name who must
act. While a gate is held, the merged pull request says so in its labels, the triage board
lists it, the run's close-out waits, and the project does not publish a final release.

<!-- site:figure gate-ledger -->

<!-- site:illustration outbound-dock -->

## What are the seven gates?

A gate names a role. There are seven: `developer`, `reviewer`, `tester`, `ops-pre`,
`ops-post`, `owner` and `security`. Three of them hold something:

| Gate | What it holds |
|---|---|
| `ops-pre` | the merge itself: the queue lands the pull request only after the DevOps stage released it |
| `ops-post` | the merge's close-out, and the final release |
| `tester` | the merge's close-out, and the final release |
| the other four | nothing: they are recorded, never enforced |

The two ops gates guard manual work, such as a key that must exist or a service to restart.
Some of that work must happen before the merge, and some after it. So a run gets `ops-pre`
only when its plan has an operation with `phase: pre-merge`, and `ops-post` when its plan
has an operation with `phase: post-merge`. A plan whose operations fr cannot read gets both.
A pull request with no pre-merge operation has no `ops-pre` hold. The queue's CI checks
still apply, including the acceptance amendments of earlier pull requests in its slot.

An acceptance row that a person walks before the merge (`client-live`, `prerelease`) adds no
gate of its own. The pre-merge operation that names it in `rows:` adds `ops-pre`, so the row
is walked inside the DevOps stage, and `deliver` refuses a run where such a row has neither an
operation nor a written reason. An operation added or corrected after delivery reaches the
open pull request with `fr ops publish --run <id>`: it holds the merge again and takes off a
pass that no longer covers the run (the [fr ops guide](../ops.md) has the details).

The triage merge queue lands a pull request that holds `gate:ops-pre` only after the DevOps
stage passed it (the label `gate:ops-pre-passed`, with a marker comment from the stage;
the older `fr-queue:release` is read as the same pass).
`gate:ops-post-passed` releases the close-out. Nothing blocks a merge you make by hand in the
forge's own UI, which is why the label is the ledger and not a lock. A pull request that
merged while its `ops-pre` was not passed holds the final release, and `fr release status`
names it. A pass counts only when a person with write access added the label and wrote the
marker: a label on its own holds the release too. A post-merge pass label needs the same,
[below](#what-a-pass-label-needs).

These two gates replace the one `devops` gate of earlier versions. fr still reads that old
name everywhere it was written, as `ops-post`: in a spec, a journal, a strategy, a label, a
marker comment. On an open pull request, the old `gate:devops` label also holds the merge as
`ops-pre`, but only while the run's plan has a pre-merge operation. fr reads the plan at the
pull request's head together with the run's cursor. When it cannot read the plan, the label
holds the merge, so an unread plan never lets a merge through. An old `gate:devops-passed`
passes `ops-post` and never `ops-pre`. fr no longer writes the old name.

## Which gate does a run get?

You do not choose a gate at the end. fr decides it from the spec, and the first match wins:

1. a `gate: <gate>` line in the spec's `## Verification` section sets the run's gate, and
   `gate: <row-id>=<gate>` sets one acceptance row's;
2. the repo's remap for the verification kind, `exit: {gates: {<kind>: <gate>}}` in
   `.fr/triage.yaml`, in its configuration space (on `fr-config` under quiet);
3. the `gate:` in the verification strategy's own manifest (the shipped `live` strategy
   says `tester`; see [verification strategies](../verification-strategies.md));
4. `none`.

On top of that, a run whose plan carries manual operations gets its ops gates added
(`ops-pre`, `ops-post`, as above), whatever the spec says. A spec cannot name `ops-pre`: it
comes from the plan's operations alone. `fr verification exit --run <id>` prints the kinds and gates the rules give. A
repo can switch the whole thing off with `artifacts.gates: off`; then fr computes, labels and
holds no gate.

## What if a run ships to more than one environment?

A spec can declare environments in order with `environments: staging, prod` in its
`## Verification` section. Each post-merge gate then exists once for each environment, as
an **instance**: `ops-post@staging`, `tester@staging`, `ops-post@prod`, `tester@prod`.
`ops-pre` has no instances. A Test
Plan step says which instance it belongs to with a tag such as `[tester@prod]`, and a
`gate:` line may name an instance too. A spec with no `environments:` keeps the plain
`tester` and `ops-post` gates, and nothing else changes. An environment name has at most 29
characters, so that the longest label, `gate:ops-post@<env>-passed`, fits the forge's limit of
50. The plan's self-review refuses a longer one. fr still reads a name of up to 31 characters,
the limit before this rule, so a spec that merged with one keeps working. An old label with
such a name, `gate:devops@<env>`, is passed with its old `-passed` label, the only one that
fits.

The instances have a fixed order: the unscoped ones first, then each environment in the
order the spec declares it, its ops-post instance before its tester instance. fr passes them
in that order only. `fr gate pass` refuses an instance while an earlier one is still held,
and names the command that walks the earlier one.

## Why are the labels the ledger?

When fr delivers the run, it puts a `verification:<kind>` label and a `gate:<gate>` label
for each post-merge gate on the pull request. With environments, there is one label for each
instance, such as `gate:tester@prod`. A gate is **held** while the pull request has
`gate:<g>` and no `gate:<g>-passed`; an instance is held the same way, and a held instance
holds the release as the plain gate does. The passed label is the record of a pass. fr
removes a post-merge one only when it does not count, just before it passes that gate again
([what a pass label needs](#what-a-pass-label-needs)). `gate:ops-pre-passed` can also come off
with no new pass: `fr ops publish` removes it when the pass no longer covers what the run owes,
and the merge queue's driver removes it when the pull request's diff or the obligations changed
after the pass. A label that names a gate but has a mistake in it, such as `gate:ops-post@Prod`
(an environment name starts with a lower-case letter), still holds its gate, and no passed label
releases it: change the label to a correct one. The board names such a label. Under the
`repo` placement nothing about a gate lives in a file in the repo, so passing one needs no
commit. Under quiet, `fr gate pass --yes` also appends the pass to the feature's
`after-merge/gate-passes.yaml` on the `fr` branch and pushes it; the label stays the ledger.
The feature is the one that the pull request merged, also when its branch name was used
again. If fr cannot tell which one that is, it refuses before it changes the label. Then
`--run <id>` names the run whose feature it is. For a pull request that belongs to no
feature, or when no run could name it, fr says so, and the pull request alone records the pass.

A run on a `schema: 2` workflow also publishes what it owes. At delivery fr comments an
obligations marker on the pull request: the run, a digest of the reviewed obligations,
whether `ops-pre` is owed, and each post-merge instance. Removing a label does not remove
what the marker says is owed. Each pass of that run names the run and the digest. A
post-merge pass also names the landing, which is the merged head. A pass for another run,
another landing or an older declaration does not count, and neither does a pass without
these names. When two runs on one pull request both owe `tester@prod`, the label changes
to passed only after both runs have passed it. Until then `fr gate pass` records the first
pass and names the run that still owes it. A delivered declaration that changes at the
same head voids the `ops-pre` pass. The queue, `fr release status` and the release checker
(`scripts/release_check.py`, which reads them through `scripts/release_forge.py`) read the
same markers, and count a marker only from an account with write access.

fr publishes the obligations marker whether or not labels are on. When it cannot publish it
while the run owes something (no forge to ask, the PR not found, comments turned off, or an
account the readers do not trust), or cannot read what the run owes, delivery holds. Under
the stealth placement fr posts no marker, so a typed pass of that run cannot be bound and
its post-merge gates hold. A later delivery edits fr's own marker for the run in place, so
the run keeps one digest on the pull request. A marker the readers cannot parse, a later
marker that names the same run and digest with other obligations, or a run whose markers
name a second digest that its source cannot confirm, reads as unknown: the
queue, the release checker and `fr gate pass` then hold. `fr gate pass` also holds when it
cannot read the pull request's comments. A post-merge tester pass of a planless fix needs
the private receipt this host recorded when a human confirmed each step: a journal entry
alone passes nothing.

## Who passes a gate?

A person passes a gate, or a record shows that the work the gate guards is done.

- **Tester.** When the gate has acceptance rows and every one of them is walked in the
  merged rows and nothing recorded still holds the gate, the triage driver passes the gate
  itself. It checks the same steps, rows and operations as `fr gate pass`, but more
  strictly: it leaves out what was recorded before the merge (below), and a row must be
  walked on each harness it names. `fr gate pass` by hand judges the records as they stand.
  A tester instance needs the recorded
  outcome of each Test Plan step it owns, and each of its rows must be walked. An ops-post
  instance that the operations do not take over also needs the evidence of each operation.
  When the rows are walked and something is still open, the driver passes nothing and says
  `gate-held`, once. The line names each open item and the command that records it:
  `fr tester gate --run <id>` for a tester gate, `fr ops gate --run <id>` for an ops gate. A row is walked when its status
  is `walked` and its latest walk passed: a later failing walk opens it again. A row that
  names harnesses also needs a passing latest walk on each of them; until then the line
  names the harness still owed. The driver
  serves only quiet and stealth repos, and it also reads the walks, the Test Plan outcomes
  and the evidence of the run's own plan's operations recorded after the merge, once they are
  pushed. It reads the run, its spec, its plan
  and its rows as they stood when the pull request merged: the forge's log of pushes to the
  `fr` branch (under stealth, to the tracking branch) says which commit that was, and the
  driver keeps the answer in its state, so an edit pushed after the merge changes nothing
  the gate asks for. What that commit already holds counts for nothing: a walk, a Test Plan
  outcome or an operation's evidence recorded before the merge does not pass the gate by
  itself, and a row marked `walked` then is not walked. When those rows would otherwise have
  passed the gate, the driver says `gate-held`, once, naming them, what else is open and the
  walker. Walk the gate after the merge, and record the outcomes then, even when you recorded
  them before; an outcome recorded as owed before the merge counts once you settle it after.
  Two things recorded before the merge belong there and count: the evidence of a `pre-merge`
  operation, and the n/a of a step that the merged spec declares as nothing to walk, while
  the spec judged now still has that very step: its words, its gate tag and its pointers.
  When that commit cannot be told (the log is cut short or cannot be read,
  the branch did not exist yet, the merge time is unknown), or what it holds cannot be read, the driver passes none of the
  pull request's gates and says `gate-held`, once, with the reason and the way out. When only
  the operations of the run's plan cannot be read, it says the same of each ops gate. The way out under quiet:
  walk the gate and pass it with `fr gate pass`. Under stealth, `fr gate pass` and the walkers'
  pass are refused in a stealth workspace: the walker records the walk, and a person with write
  access to the target changes the label, for example `gate:tester` to `gate:tester-passed`, and
  comments `<!-- fr:gate-pass tester -->` on the pull request. Without that comment
  [the label does not count](#what-a-pass-label-needs).
  Where fr may write no label (a stealth workspace, or `forge.labels: off`), the driver's own
  pass is refused too, and it says so once. The driver also passes no gate that a run's
  obligations marker (above) says is owed: its walker passes it, or `fr gate pass --run <id>`.
  The driver only adds to the run's own rows: only a
  retired row is left out. When it cannot judge what a ledger says of a row, that row
  counts as not walked. A drive of the whole scope also does this for a merged pull request that no open batch covers: one outside
  every batch, or one whose batch has closed out. The pull request must come from the repo
  itself, not a fork. Its run is the one whose cursor records the pull request; when none
  does, the only run on its branch (the run's live and archived cursors count as one), unless
  that run records another pull request. When no run can be told, the driver says so once,
  passes nothing, and names the way out as above. It never passes a run-level gate
  that no row inherits, nor an ops gate added because the plan has operations: those
  need an explicit pass. Otherwise you walk the steps and rows with `fr tester gate --run <id>`
  ([the tester gate](../tester-gate.md)), walk the rows
  ([fr-acceptance](fr-acceptance.md)) or record the pass by hand:

        fr gate pass --pr 123 --gate tester --notes "walked the install on a clean machine" --yes

- **DevOps.** The stage that does the operations, runs the probes and then passes the gate is
  its own command; [the DevOps gate](fr-devops-gate.md) covers it. `fr gate pass --gate ops-post`
  refuses while any recorded operation, ops-post test step or ops-post row is still open.

`fr gate pass --gate <instance>` takes an instance such as `tester@prod`; it also refuses
while an earlier instance is held. It reads the run's records for both gates. The run is `--run <id>`, else the run
whose branch is the pull request's head branch. It refuses while a step the gate owns has no
`ran` or `n/a` outcome, or a row the gate owns is not walked, and it lists each one. For
`--gate tester` with no run, it passes as before. A test step can name the rows it proves,
`(rows: <id>, …)`, so that recording the step `ran` with `fr closeout outcome` also walks
those rows. A step that no gate owns can also say that there is nothing to walk: it has
no gate tag and no op or probe pointer, and its text starts with the words `Nothing to
walk`. `deliver` then records the outcome `n/a` for it, so nobody has to walk it and the
close-out does not wait for it. A step with a gate tag is that gate's to walk, whatever
its text says: `deliver` never records an outcome for it. When nothing is left to check
after the merge, write the whole Test Plan as that one line, `Nothing to walk: <reason>`.
fr reads other prose there, such as `None: CI proves it`, as an open step that would hold the
close-out. So the steps that accept a spec, `fr plan self-review` and `deliver` refuse it and
print the accepted form. A spec that already merged is not asked again: record its step with
`fr closeout outcome --step 1 --na`.

`fr gate pass` comments what passed the gate on the pull request and swaps `gate:<g>` for
`gate:<g>-passed`. Without `--yes` it prints what it would do. It also closes eligible
`fr:owed` trackers fr filed for that pull request and gate. **The recorded pass stands
even if a tracker stays open.** It does not authorize closing a GitHub parent while
a child is open or the child list cannot be verified.

### What a pass label needs

A post-merge pass label, such as `gate:tester-passed` or `gate:ops-post@prod-passed`, counts
only when two things are true. A login with write access, and no bot, added the label last.
And a comment by such a login opens with the `fr:gate-pass` marker of the same gate instance.
`fr gate pass` and both walkers write that comment. A label that someone swapped in by hand has
none, so it passes nothing. Its gate still holds, also when the `gate:<g>` label is gone. Every
reader of the gates applies this rule: `fr release status`, the release check, the train's
release, the merge queue's list of gated pull requests, the driver's close-out, a batch that
waits for another, the board, both walkers and the acceptance matrix. When fr cannot read the
comments, who added the label or the repo's settings, whether the gate passed is unknown, and
nothing treats it as passed. With `forge.comments: off`, no pass leaves a comment, so the label
alone counts.

This stops a careless swap. It does not stop a login with write access that also writes the
`fr:gate-pass` comment by hand: fr cannot tell who typed a comment.

A gate whose pass label does not count is held, so you pass it as any held gate: with its
walker or `fr gate pass`. The pass makes its usual checks. It first puts the `gate:<g>` label
back in place of the pass label, then comments and adds the pass label again. The forge records
no one for a label that is already on, so only this new add makes the pass count. When a step
fails after the hold went back, the gate stays held, and you run the pass again. `collect` keeps
its answer for a pull request whose pass labels all count, at least until that pull request
changes, also when the login that passed the gate loses its access. A pass label that did not count, or that it
could not check, it checks again each time it reads the repo.

After the pull request's last gate, fr reads `queue.release` from the fetched default
branch of `origin` (under quiet, `origin/fr-config`). With `train`, the driver
handles the release on its next pass. With `none` or no declaration, the queue does
not release. The old `workflow` mode is refused: choose `train` or `none`. If the
configuration cannot be read, fix it rather than passing the gate again.

## What gets released while a gate waits?

A release train considers every pull request merged since the last **final** tag,
including those in the train. Which ones those are is read per commit after that tag:
the pull requests the forge says it merged with the commit, or, when it names none, the
number in the commit's title. If a gate still holds the final, or its state cannot
be established, the train can make a **release candidate**, `vX.Y.Z-rc.N`, only
when something installable changed since the newest release tag the tree contains,
final or candidate. A candidate leaves change fragments pending.
Under quiet, a pull request that fr cannot read at all stops the build instead, because its
change fragment is not known.
Documentation, tests and a change fragment on its own do not count as installable.

After the last gate passes, the next train can make the final. The release
workflow does not make releases: it verifies the landed commit, rechecks whether
a gate still holds a final, tags it and publishes it. A failed or incomplete
gate read cannot confirm a final. Where the forge reports a pushed landing as
closed without merging, the checker uses the landing date from Git and reads
the pull request's labels from the forge.

To request a particular number, use `fr triage queue release --version <X>`.
It does not bypass a gate: while a gate holds the final, an asked final is refused
and the ask is dropped, shown as a Need. Ask again once the gate has passed. When a gate's state
cannot be read, an asked final is not made, but the ask stands and a later pass tries again; an
asked release candidate can still be made. A pull request that cannot be read does the same under
`repo`; under quiet neither is made, and the ask stands.
Neither the release workflow nor `fr release status` reads an old queue hold.

## How do you see what a run still owes?

Run `fr run dod <run-id>`. It prints the run's **Definition of Done**: each item that a
held gate owns (ops, Test Plan steps and rows), the plan's `[manual]` phases, and the open
`owed` entries of the run's journals. Each item is either discharged or owed, with a reason.
fr derives this list from what the spec, plan and journals already say, so you never write
it. The command writes no file itself, though fr may first migrate stale files, as for every
`fr run` command but `fr run ready`. It runs on the host and exits 1 while any item is owed. The close-out brief that
`fr pickup --run` prints ends with the same list.

## What about old work, and the DevOps stage?

Work that merged before gates existed has its asks scattered in rows, manual phases and
closed issues. `fr gate backfill` finds them and puts each where the ledger and the board look;
[its guide](../gate-backfill.md) has the flow. The DevOps stage, with its eight steps and the
trust model for probes, is on [its own page](fr-devops-gate.md).

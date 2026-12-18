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
  - scripts/release.py
  - docs/verification-strategies.md
  - docs/exit-gates-release-walk.md
  - docs/gate-backfill.md
reviewed: 2026-12-18 explain train and workflow advice after the last gate; 2026-12-17 the queue writes no release hold, only the release script reads an older one; an ops-pre pass counts for the release only with its marker and a write-access label (gates-and-queue review p3-r4); 2026-12-16 the devops gate is two gates, ops-pre and ops-post; the old name is read, never written; an environment name has at most 29 characters (gates-and-queue R29a, R29b); 2026-12-15 still true; the gate backfill guide only gained a reviewed stamp (clean-layout-run-id); 2026-12-15 still true; the quiet ops-gap check folds the pinned feature root over every merged feature's rows, so an amendment of another feature's row no longer refuses stage 1 (fix ops-gap-quiet-cross-feature-rows); 2026-12-13 still true; one module now says where each of fr's files is, and no file moved (fr-branch-layout); 2026-12-12 the driver reads what was recorded after the merge (walks-after-merge); 2026-12-12 under quiet the driver holds a gate whose walk was recorded after the merge, and the gate's own command counts that walk (gate-after-move-to-quiet); 2026-12-09 still true after quiet-cutover phase 1 (the artifact root is named through one constant in tests and scripts; no behaviour changes); 2026-12-08 metadata-off-product-branch phase 5, deliver records n/a for a Test Plan step no gate owns that starts with the words Nothing to walk (R10, review p5-r2); 2026-12-08 `fr gate pass` finds the run of another feature through the artifact view, still true; 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-11-30 gate instances - `environments:`, `[gate@env]` tags, `gate:<instance>` labels, the gate order and the refusal in `fr gate pass --gate <instance>`, and `fr tester gate` (tester-gate-walker R1-R6, R9); 2026-11-28 still true; the strategy guide now says the per-kind variable stops in fr 9.2, which this page does not mention; 2026-11-28 tester-gate-auto-pass, the driver also passes a walked gate on a merged pull request outside every batch; 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage's final line that read it (ops-gate-truth R17-R20); 2026-11-28 `fr gate pass` refuses on the rows and steps a gate owns, for both gates, and a row counts as walked only when its latest walk passed (ops-gate-truth R10, R11); 2026-11-27 still true; docs/verification-strategies.md changed only its reviewed stamp (run-verdict,; 2026-12-05 a mistyped gate label (gate:devops@Prod) now holds its gate and the board names it; fr gate pass without --run is no longer refused by an archived cursor of an older shape (batch gate-truth-2); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-11-30 gate instances - `environments:`, `[gate@env]` tags, `gate:<instance>` labels, the gate order and the refusal in `fr gate pass --gate <instance>`, and `fr tester gate` (tester-gate-walker R1-R6, R9); 2026-11-28 still true; the strategy guide now says the per-kind variable stops in fr 9.2, which this page does not mention; 2026-11-28 tester-gate-auto-pass, the driver also passes a walked gate on a merged pull request outside every batch; 2026-11-28 the Definition of Done, derived from the gates, manual phases and owed entries, `fr run dod` and the pickup briefs and the DevOps stage's final line that read it (ops-gate-truth R17-R20); 2026-11-28 `fr gate pass` refuses on the rows and steps a gate owns, for both gates, and a row counts as walked only when its latest walk passed (ops-gate-truth R10, R11); 2026-11-27 still true; docs/verification-strategies.md changed only its reviewed stamp (run-verdict,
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

The triage merge queue lands a pull request that holds `gate:ops-pre` only after the DevOps
stage passed it (the label `gate:ops-pre-passed`, with a marker comment from the stage;
the older `fr-queue:release` is read as the same pass).
`gate:ops-post-passed` releases the close-out. Nothing blocks a merge you make by hand in the
forge's own UI, which is why the label is the ledger and not a lock. A pull request that
merged while its `ops-pre` was not passed holds the final release, and `fr release status`
names it. A pass counts only when a person with write access added the label and wrote the
marker: a label on its own holds the release too.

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
   `.fr/triage.yaml`;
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
holds the release as the plain gate does. The passed label is the record of a pass, and nothing
removes it. A label that names a gate but has a mistake in it, such as `gate:ops-post@Prod`
(an environment name starts with a lower-case letter), still holds its gate, and no passed label
releases it: change the label to a correct one. The board names such a label. Nothing about a gate lives in a file in the repo, so passing one needs no commit.

## Who passes a gate?

A person passes a gate, or a record shows that the work the gate guards is done.

- **Tester.** When the gate has acceptance rows and every one of them is walked on the
  default branch and nothing recorded still holds the gate, the triage driver passes the gate
  itself. It makes the check `fr gate pass` makes. A tester instance needs the recorded
  outcome of each Test Plan step it owns, and each of its rows must be walked. An ops-post
  instance that the operations do not take over also needs the evidence of each operation.
  When the rows are walked and something is still open, the driver passes nothing and says
  `gate-held`, once. The line names each open item and the command that records it:
  `fr tester gate --run <id>` for a tester gate, `fr ops gate --run <id>` for an ops gate. A row is walked when its status
  is `walked` and its latest walk passed: a later failing walk opens it again. Under the quiet
  placement the driver also reads the walks and the Test Plan outcomes recorded after the
  merge, once they are pushed. The driver only adds to the run's own rows: only a
  retired row is left out. When it cannot judge what a ledger says of a row, that row
  counts as not walked. A drive of the whole scope also does this for a merged pull request that no open batch covers: one outside
  every batch, or one whose batch has closed out. The pull request must come from the repo
  itself, not a fork. It needs exactly one run on its branch (the run's live and archived
  cursors count as one), and that run must not name a different pull request. When the run
  check fails, the driver says so once and passes nothing. It never passes a run-level gate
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
its text says: `deliver` never records an outcome for it.

`fr gate pass` comments what passed the gate on the pull request and swaps `gate:<g>` for
`gate:<g>-passed`. Without `--yes` it prints what it would do. It also closes eligible
`fr:owed` trackers fr filed for that pull request and gate. **The recorded pass stands
even if a tracker stays open.** It does not authorize closing a GitHub parent while
a child is open or the child list cannot be verified.

After the pull request's last gate, fr reads `queue.release` from the fetched default
branch of `origin` (under quiet, from `origin/fr-config`). With `train`, the queue
driver handles the release on its next pass. Otherwise fr prints the workflow command.
If the checkout is for another repo or forge, the ref is unavailable or the configuration
is invalid, fr says why it cannot choose between the two. Check the configuration
rather than passing the gate again.

## What gets released while a gate waits?

This is where the gates meet the release. On every push to `main`, and once a day because a
gate can pass with no push, the release script looks at every pull request merged since the
last **final** tag. If any still holds a post-merge gate:

- it cuts a **release candidate**, `vX.Y.Z-rc.N`, published as a pre-release. It consumes no
  change fragments, so it does not spend the version the final will have;
- or it cuts nothing, when nothing installable changed since the newest candidate that `main`
  contains (or since the last final). A candidate tag on another commit is never the
  comparison point. Documentation, tests and a fragment on its own are not installable.

Once no pull request waits, the next run cuts the **final** release and consumes the
fragments. People who install candidates test what merged while the gates are open; people
who install finals only ever get what every gate passed.

Release candidates are the safe direction when fr is unsure. The state is **unknown** when
one of these happens:

- the script cannot read the labels;
- the read of merged pull requests comes back at its limit;
- a pull request the git log names is missing from that read, and the forge does not report it as closed without a merge;
- the decision itself fails.

A pull request that the forge closed without a merge, after the queue pushed its commit, still counts as landed. The script then reads its labels and its closed state with `gh pr view`. Only the date comes from the git log: it is the commit's date.

Unknown cuts a candidate, never a final and never an error. A token that cannot read
labels therefore means candidates only, until someone fixes it. An explicit `--version`
releases a final without asking the ledger: it is the operator's override, not a way around
a hold.

The merge queue writes no hold on the release any more: it has no waves, so no wave can
be half landed. Only the release script still reads the hold that an older driver may have
left. While that hold is open and was refreshed in the last day, the script cuts nothing,
candidate or final, and when the queue is done the release clears it. `fr release status`
lists what is waiting and reads no hold.

## How do you see what a run still owes?

Run `fr run dod <run-id>`. It prints the run's **Definition of Done**: each item that a
held gate owns (ops, Test Plan steps and rows), the plan's `[manual]` phases, and the open
`owed` entries of the run's journals. Each item is either discharged or owed, with a reason.
fr derives this list from what the spec, plan and journals already say, so you never write
it. The command writes no file itself, though fr may first migrate stale files, as for every
`fr run` command. It runs on the host and exits 1 while any item is owed. The close-out brief that
`fr pickup --run` prints ends with the same list.

## What about old work, and the DevOps stage?

Work that merged before gates existed has its asks scattered in rows, manual phases and
closed issues. `fr gate backfill` finds them and puts each where the ledger and the board look;
[its guide](../gate-backfill.md) has the flow. The DevOps stage, with its eight steps and the
trust model for probes, is on [its own page](fr-devops-gate.md).

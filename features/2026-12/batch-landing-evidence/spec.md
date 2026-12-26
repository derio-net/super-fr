---
fr_schema: 4
---
# A gate is judged by the evidence of the commit that landed

The wave driver passes a merged PR's post-merge gate by itself when every row of the gate reads
walked and nothing else holds it. It reads two things wrongly.

Under quiet and stealth it reads the run's cursor, spec, plan and rows at the tip of the placement
branch, so an edit made after the merge changes what the gate asks for (super-fr#1954). Under every
placement it counts evidence that the PR brought with it, so a walk or an outcome written before the
merge passes a gate that exists to ask for one after it (super-fr#1885).

Both were confirmed in the code at `bcf91c3ff`: `runview.commit_for` answers None (the tip) for any
placement but `repo`, and `ledger._blockers` calls `gate_blockers` with no exclusions while
`gated_rows_at` reads each row with a plain `row_walked(r)`. The design follows the operator's
decisions of 2026-12-17 and 2026-12-22 on the two issues.

In this spec the **landing baseline** of a merged PR is one commit: under quiet and stealth the
placement branch's tip when the PR landed, under `repo` the merge commit on the default branch.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Under quiet and stealth, an automatic pass judges a merged PR by the run cursor, spec, plan, ops, journals and rows as the placement branch held them when the PR landed. A later edit of those files neither adds nor removes anything the gate asks for. |
| R2 | What was recorded after the merge is still read at the placement branch's current tip: the feature's own `after-merge/` directory, and what other features say of the run's rows, as today. |
| R3 | The commit of R1 comes from the forge's push log of the placement branch, whose times the server sets: the commit the last push before the PR's merge time left the branch at. A date written in a commit decides nothing. |
| R4 | The commit is known only when the log proves it. It is unknown, with a reason that says which, when: the forge has no such log or the read fails; the log does not reach back to the merge; the branch did not exist then; a push has the same time as the merge; two neighbouring pushes do not join up; the log does not yet hold the fetched tip; the commit is not here or is no ancestor of the fetched tip; or the merge time is not known. |
| R5 | The driver keeps what it found, once per merged PR, in the triage state: the repo, the PR, its merged head, its merge commit and merge time, the placement, the commit, and the feature and run read there, or the reason when no later read can find the commit. A reason that may pass (a failed read, a log that lags) is not kept. A pass that only prints its plan keeps nothing. A kept record is checked against the PR, the branch's history and what is read at the commit each time it is used; one that disagrees makes the baseline unknown. It is dropped once the PR holds no post-merge gate. |
| R6 | While the baseline is unknown, the driver passes none of the PR's gates and plans nothing from its rows. It says so once per PR, gate and reason, and names the command that passes the gate by hand. It never reads the current tip instead. |
| R7 | An automatic pass counts no evidence that is already in the landing baseline: a walk of any row, a Test Plan outcome, an op's evidence. What is only recorded as owed there is no evidence, so a later record that settles it counts. Two things recorded before the merge are where they belong and count: the evidence of an op whose phase is pre-merge, and the `n/a` of a Test Plan step that the delivered spec itself declares as nothing to walk. The evidence is taken out before the rows and the blockers are judged, and a row's status counts for nothing without a walk that remains. A walk the baseline holds is taken out of every row, and a row taken back after its walk is not walked. |
| R8 | R1 to R7 hold for a batch's PR and for a merged PR outside every batch. |
| R9 | A result recorded and pushed after the landing counts, also when the same person recorded an earlier one. |
| R10 | Under `repo` the baseline is the PR's merge commit, which must be on the default branch. The artifacts are read at the default branch's tip, as today, and R7 takes out what the merge commit holds. When that commit holds no cursor of the run, or keeps its acceptance rows in the retired single matrix file, the baseline is unknown (R6). |
| R11 | The push-log reader is a function of its own: given a repository, a branch and a time, it answers the commit the branch was at, or why that cannot be told. It knows nothing of gates, so the release can use it (super-fr#1971). |
| R12 | `fr gate pass`, `fr tester gate`, `fr ops gate`, `fr release status` and the close-out decide exactly as before. |

## Design

### The push log (R3, R4, R11)

`GhClient` gains `branch_moves(repo, branch) -> Iterator[HeadChange]`: every move of a branch from
`repos/<repo>/activity`, newest first, one page read only when the caller asks for it. Every kind of
move counts (a push, a forced push, a creation, a deletion, a merge), unlike `head_changes`, which
reads pushes of a PR's head. It ends after the branch's creation and raises `PushLogCutError` when it meets
`ACTIVITY_PAGE_CAP` pages, a repeated page or an end with no creation. Both GitHub clients read the
same REST route; glab and tea raise `UnsupportedForgeOperation`. The page walk that `head_changes_of`
does today becomes the one both use.

`fr.placement.pushlog` holds the reader. `PushLog(moves)` keeps the pages it has read, so one log
serves every PR of a repository in a pass and pages no further than the oldest merge asked about.
`PushLog.at(when, tip)` answers `At(commit)` or `Untold(why, final)`, *final* when no later read can
answer otherwise. It checks that each move's `before` is the `after` of the one before it, from the
move it picks up to the newest, and that *tip*, the fetched tip, is among them. It takes no
repository, client or gate.

### The landing baseline (R5, R6, R10)

`fr.triage.baseline` finds the baseline of one merged PR. `BaselineRecord` is the kept record, in a
new `baselines:` list of `judgements.yaml` (schema 19), written by the driver alone through a
`save_baselines` beside `save_queues`. ("Landing" already means a PR's merged head in this code, so
the new names avoid it.) The record binds what the operator's contract names: the PR and its merged
head, which is the head the queue checked the approval for; the merge commit; the feature and the
run; and the obligations, by the commit that holds the spec and the plan, which cannot change. The
obligations a run published on the PR stay bound by their own digest, as today.

`find_baseline(...)` answers the kept record when it names this PR's merged head, merge time and
merge commit, else reads: under `repo` the merge commit, else the placement branch's log. The merge
time is the forge's own `mergedAt` as `collect` read it, never the first-seen time that the driver's
close-out deadline falls back to; the merge commit is `pr_view`'s. The log is asked for the branch
the placement's ref names, in the repository that ref is fetched from: `fr` of the product under
quiet, the tracking branch of the tracking repository under stealth, through a client for that
repository's own host. A forge that cannot answer is a reason that may pass. Whichever it was, the
commit must exist in the clone and be an ancestor of the fetched tip.

The driver asks for it for each merged PR whose gate it is about to read, in `_ledgers` and in
`loose_ledgers`, and writes the new records after the snapshot, before the pass acts, only with
`--yes`. So a PR's commit is kept on the first pass after it lands, while the log is short. The same
write drops the records of PRs that hold no post-merge gate any more, for a repository whose merged
gated PRs this pass read whole.

`GateLedger` gains `unknown`, the reason. `gate_actions` looks at it first, before the rows, which
are then None, and turns it into one `gate-held` report per held gate. The report names the walker
(`walker_command`) and `fr gate pass --pr <n> --gate <gate>`, with `--run` when more than one run is
on the branch. The board's phrase for `gate-held`, which says the rows are walked, is reworded to
hold for both causes.

### Reading at the baseline (R1, R2, R7 to R10)

`gated_rows_at` takes `baseline: Baseline | None`. The two driver routes always pass one or do not
call it; `fr release status` and the close-out pass none and read as before. With one:

- `read_cursors`, `_snapshot` and the feature lookup read at the baseline's commit under quiet and
  stealth. The loose route no longer shares one read of every cursor there, since each PR has its own
  commit.
- The feature is the one that owns the branch at that commit, and the tip is asked for that same
  feature. A branch used again names another feature at the tip, which must not be read, so
  `ledger._feature`, which asks by branch, gives way to one id that every tip read takes
  (`_append_outcomes`, `_recorded_rows` with its `on_disk`). The id is the same when the commit was
  in the clean layout. When it was in the old one, its feature is matched by the old directories its
  `formerly` names, through the tip index's own `formerly`. No match, more than one, or a match that
  has another id at the tip, is an unreadable ledger.
- `_append_outcomes` and `_recorded_rows` keep reading the tip (R2). The fold in `_recorded_rows`
  freezes the run's own feature by commit dates, which R3 rejects, so with a baseline it is given that
  feature's fragments as the commit holds them.
- `Baseline.evidence` holds what is there already: each row's walks from every acceptance fragment,
  and the entry ids of the run's spec and evidence journals, in each feature's own files and in its
  `after-merge/`. The names of the spec and the plan, and which op is pre-merge and which step has
  nothing to walk, come from what the commit holds, so a rename after the merge revives nothing. An
  outcome that is still owed there is left out of the set, so a later record that settles it counts.
  fr never gives a new entry an id in use; a hand-written one that repeats an id
  of the baseline does not count, and the gate stays held.
- `ops/placement.py` reads the same three sets at the DevOps stage's pin. The part that takes a view
  and answers walks moves out of it, and both call it, so it keeps its one exception: an unreadable
  fragment in an `after-merge/` is skipped, because the fold counts no walk of it either. Any other
  fragment or journal that cannot be read makes the ledger unreadable, never an empty set.
- `row_walked` and `gate_blockers` get them through the arguments they already have.

A planless debug run's gates stay with their walkers on this route, as today: the copy holds neither
its declaration nor its debug journal, and this change adds neither.

The driver's memo of a ledger read, `_ledger_rows`, is keyed on the baseline too.

### What the operator sees

A gate whose evidence was all recorded before the merge stops passing by itself and is reported as
held, with the rows and steps it still needs. A gated PR that landed before the placement branch
existed is held for good: only `fr gate pass` settles it. Both were agreed on 2026-12-22.

### What stays open

The triage state is not reviewed, so a writer who plants a `baselines:` record chooses the baseline,
as one who plants an approval does today. The push log proves something only while old commits of `fr`
cannot be removed: that is the ruleset of super-fr#2006, which the operator applies. `docs/fr-writer-trust.md`
says both.

### Not in this change

The release's own choice of a fragment (super-fr#1971), who may add a pass label (super-fr#2006), and
`fr release status`, whose row list is only printed. The configuration (`.fr/`) and the runbook that
an op may need are still read at the tip of the branch that holds them: they are reviewed there.

### Tests

Sandbox repositories with a bare origin, on both routes, with the same cases for each:

- after the landing the spec gains a step, the plan an op, a row is added, dropped or marked walked,
  the cursor names another gate: the answer is the one of the landing;
- a commit of `fr` pushed after the landing with an earlier committer date changes nothing;
- a walk and an outcome from before the landing hold the gate; the same, recorded after it by the
  same person, pass it; an outcome owed at the landing and settled after it passes it;
- a squash, a rebase and a merge commit under `repo`; a merge commit that is not on the default
  branch;
- each reason of R4, a missing `mergedAt` among them; a kept record used when the log is gone; a kept
  record that names another head; a branch used again; a landing from before the layout's conversion.

## Design shape

```diff
  packages/fr/src/fr/
    ghclient.py                   # GhClient protocol, HeadChange, the one page walk
+     branch_moves                # a branch's moves, newest first, paged on demand
    real_ghclient.py              # both GitHub clients read the same activity route
    real_ghrestclient.py
    placement/
+     pushlog.py                  # PushLog.at(when, tip): the commit, or why not
    ops/placement.py              # the pin's walks, through the shared reader
    triage/
+     baseline.py                 # a merged PR's baseline: kept, found or unknown
      model.py                    # BaselineRecord, baselines:, judgements schema 19
      batch.py                    # save_baselines
      kanban.py                   # the phrase for a held gate
      ledger.py                   # gated_rows_at(baseline=...)
      runview.py                  # which commit a read is made at
      batch_drive_types.py        # GateLedger.unknown
      pr_gates.py                 # an unknown baseline is a gate-held report
      wave_driver_snapshot.py     # the batch route
      wave_driver_execute.py      # keeps the new records before it acts
    commands/triage_drive_loose.py # the route of a PR outside every batch
  docs/fr-writer-trust.md         # what a kept record and the push log prove
```

```text
merged PR, gate held
  kept record?   no → quiet, stealth: the push log, last push before the merge time
                      repo: the merge commit, when it is on the default branch
  unknown        → gate-held, with the reason; nothing passes
  known (L)      → cursor, spec, plan, rows at L (repo: at today's tip)
                   + after-merge/ at today's tip
                   - walks, outcomes, op evidence already at L
                   → rows walked and no blockers → gate-pass
```

## Verification

- gates-ask-for-what-landed: none — sandbox repositories with a bare origin and a recorded push log; the regression tests in CI verify it
- evidence-from-before-the-merge-passes-nothing: none — the same sandbox repositories, on both routes; the tests in CI verify it
- an-unknown-landing-holds-the-gate: none — fake push logs for every reason of R4; the tests in CI verify it
- the-landing-is-kept: none — the driver's state file across passes; the tests in CI verify it

gate: developer

Nothing here needs a step after the merge, so there is no Test Plan.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-landing-evidence--landing-evidence | `derio-net/super-fr` | `2026-12-batch-landing-evidence--landing-evidence` | — |

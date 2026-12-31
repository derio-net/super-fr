---
fr_schema: 4
---
# CI reliability: fresh timings, faster scenarios and timeout recovery

Issue #2354. Two queue runs of one pull request each spent both of their attempts on shards that
hit the 20-minute job limit. Six shard jobs timed out, no test failed, and the queue handed the
pull request back as red. Three causes meet there. The shard plan used timings from Dec 24. A few
integration tests are far slower than they need to be. The queue cannot tell a timeout from a test
failure. This spec fixes all three, in one pull request.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A queue run whose shards ran exactly the collected tests publishes one sealed timing file. The file names the run, its attempt, the commit, the time of measurement and the number of tests. A run whose shards did not all succeed, or did not run exactly the collected tests, publishes none. |
| R2 | When a landing on `main` reuses a queue run's proof, `main` stores that run's sealed timings in its own cache, where pull-request and queue runs can read them. No test runs again for this. Only the run the landed lane trusts is read. |
| R3 | Timings are stored only when they are valid, come from that trusted run (or from a full run on `main` itself), and are newer than the stored ones. Anything else keeps the stored timings and says why. Failing to store timings never turns a landing red. |
| R4 | Each CI run chooses one timing file, and every shard of the run splits by it, re-runs of its jobs included. Stored timings that are missing or invalid fall back to the committed `.test_durations`. The run reports the source, the measuring run and the age of the file it chose. |
| R5 | The committed `.test_durations` is refreshed from a green queue run's own measurements. |
| R6 | The cost of `test_fr_branch_convert_real_copy`, `test_placement_stealth`, `test_cutover_rehearsal` and `test_placement_quiet` is measured step by step, and the measurements are published in the pull request. |
| R7 | On GitHub's runners the real-copy test takes at most half its baseline time, and each of the other three takes at least 25% less than its baseline. The baseline and the result are each the median of at least three green runs. The pull request also shows the slowest shard before and after. A target that cannot be met without losing coverage is reported with its measurements and put to the operator. |
| R8 | The four tests keep what they prove: a real conversion of this repository's own branch, both placements, isolation, and every end-to-end step. No assertion is removed or relaxed, no test is dropped or skipped, no runner is added and no time limit is raised. |
| R9 | A speed-up in fr's own code changes no output, exit code or write of any command. |
| R10 | The queue calls a candidate's red CI a *confirmed timeout* only when every failure is explained by the job time limit: the only checks that failed are gate checks, and each cancelled job of their runs either concluded `timed_out` or carries GitHub's own annotation that it exceeded its maximum execution time. A cancelled conclusion alone is never enough. |
| R11 | On a confirmed timeout the queue re-runs only the jobs that did not succeed, on the same commit. One pull-request head gets at most two such retries, so three runs. The count is in the queue's record. It survives a driver restart, a rebuild and a move of `main`, and starts again only for a new head or after the operator's retry. |
| R12 | One timed-out attempt is counted once and never retried twice, also when the driver stops between recording a retry and asking the forge for it. |
| R13 | When the retries are spent, or a re-run cannot be started in time, the queue sets the pull request aside as an *infrastructure hold*. It keeps its approval, no session is asked for a code fix, and no release is called at fault. The entries ahead of it land and the others go on without it. |
| R14 | The hold is shown wherever the queue's state is: the driver's output, the board, `fr triage queue list` and the pull request's queue comment. It names the run, the timed-out jobs, the number of attempts and the next action. |
| R15 | `fr triage queue retry` lifts infrastructure holds and gives each a fresh set of retries. A new head lifts its own hold. Either way the pull request joins a new candidate, which needs its own green CI. |
| R16 | A real test failure keeps today's recovery, also when a timeout happened beside it. So does a cancellation that is not a confirmed timeout, such as a manual one: neither uses up a timeout retry. |
| R17 | While the evidence for a cancelled job cannot be read, the candidate waits: nothing is retried, set aside, handed back or landed on it. The operator is asked once that has lasted `queue.check_wait_minutes`. |
| R18 | A timeout is never a pass. A candidate lands only on the proofs that exist today, for its exact commit. `split-check`, `coverage` and `ci-ok` gate what they gate today. |
| R19 | A release-only train that times out gets the same two retries. When they are spent the train ends with an infrastructure hold on the release and no release fault. No release-only train forms again on the same `main` until the operator's retry. |

## Design

### A. Timings from the queue to the next plan (R1-R5)

GitHub lets a run read caches of its own ref and of the default branch only. A cache saved on
`fr-queue/**` is therefore invisible to every later run, and must be saved again from `main`.
Artifacts have no such boundary: a job with `actions: read` can download another run's.

`scripts/shard_timings.py` is new, stdlib only, and owns the sealed file:

`{schema: 1, run, attempt, sha, event, ref, measured_at, tests, durations: {<test>: <seconds>}}`

- `seal` runs in `split-check`, after `split_check.py check` passed, on a push to `main` or to
  `fr-queue/**`. It merges the shards' files into the sealed form. The job uploads it as the
  artifact `suite-timings`, kept 7 days.
- `accept` decides whether a sealed file replaces the stored one. It checks the schema, that the
  run and commit are the expected ones, that `tests` equals the number of entries, and that every
  duration is a finite number of zero or more. It refuses a file not newer than the stored one. A
  refusal is a warning and exit 0, with no save.
- `choose` writes the plan's file from the stored timings, or from `.test_durations` with the
  reason. It prints one notice and a job summary line: source, run, commit, age and test count. For
  the committed file the age is that of its last commit.

`ci.yml` changes:

- A new job `store-timings` runs only in the `landed` lane. It downloads `suite-timings` from
  `classify`'s `trusted_run`, restores the stored file, runs `accept`, and saves the result under
  `suite-timings-v1-<measuring run>-<attempt>`. It has `actions: read` and no write scope. It is not
  one of `ci-ok`'s needs, and it is `continue-on-error`, so it cannot fail a landing (R3).
- A full run on `main` stores its own timings through the same `accept`.
- `plan` restores the prefix `suite-timings-v1-` and runs `choose`. The old `test-durations-*`
  entries hold no run, commit or time, so they are not read. Until the first landing after this
  change, plans use the refreshed committed file.
- A shard cut off by the time limit today uploads its untouched copy of the plan as its
  measurements. Shards upload their timings only when they finished.

Trust: a fork cannot push to `fr-queue/**`. `classify` already takes a run as `trusted_run` only
when it is a successful push run of this workflow on that prefix, for the exact commit that landed.
A pull request's run can write only a cache scoped to itself.

Two landings within seconds of each other could store the older file last. Landings are made one at
a time and minutes apart, and the next one corrects it, so nothing guards against this.

### B. The four slow tests (R6-R9)

Baseline from three green runs with ten shards (52752051283, 52843162631, 52889289214), seconds:

| Test | Run 1 | Run 2 | Run 3 | Median | Target |
|---|---|---|---|---|---|
| `test_fr_branch_convert_real_copy` | 512 | 580 | 430 | 512 | 256 |
| `test_placement_stealth` | 243 | 353 | 209 | 243 | 182 |
| `test_placement_quiet` | 167 | 232 | 192 | 192 | 144 |
| `test_cutover_rehearsal` | 192 | 141 | 125 | 141 | 106 |

Measured on a loaded macOS host, where the real-copy script took 1113 s:

| Step of the real-copy script | Seconds | Cause |
|---|---|---|
| Find the newest commit in the old layout | about 155 | one `git ls-tree` and two `grep` per commit of `origin/fr`, 5463 commits, more with every push |
| Two `says` reads | at least 370 | most of it is git: 10,619 processes in one read, because the helper calls fr's functions without the git answer cache every fr command opens |
| `fr placement convert --yes` with its check | about 306 | to be profiled |

Changes with a measured or directly read cause:

- Find the commit with a constant number of git processes.
- Open in the `says` helper the caches an fr command opens. A trial gave byte-identical output. The
  released fr is asked the same way where it has those caches.
- Run the released fr's read beside the conversion. They use separate clones and home directories.
  The script waits for it and fails when it fails.
- Remove repeated work inside the conversion check and the debt report where the profile shows it.
  `old_layout.py` is pinned by its hash and is not edited.

The other three tests start about 66 to 90 `fr` processes each, and nearly all their time is in
them: 295 of 304 s for `placement-quiet`, about 3.9 s per call on the same host. `fr --version`
takes 0.67 s, of which 0.53 s is importing every command module. `fr.cli` therefore loads a command
group's module when that group is used. Help, the command tree, completion, exit codes and the
artifact trigger stay as they are. That is not enough for the target, so the commands these scripts
call most (`run resolve`, `run advance`, `push`, `closeout feature`) are profiled, and repeated git
reads and repeated parsing are removed where the profile shows them.

A change that saves nothing measurable is not kept.

### C. Confirmed timeouts in the queue (R10-R19)

GitHub ends a job at its limit with the conclusion `cancelled` and the annotation "The job has
exceeded the maximum execution time of 20m0s". `ci-ok` then fails. The queue reads that as a
cancelled run: it re-runs once, builds the slot again, re-runs once more, and ejects the pull
request as red.

**Reading.** `fr.triage.ci_timeout` is new and holds the pure rule of R10 over the records of
`commit_checks` and the annotations of each cancelled job (`check_annotations`, which exists). It
answers *timed out* with the runs, attempts and job names, *not a timeout*, or *unread* with the
cause. The queue asks it before `rerun_verdict`. Only *not a timeout* goes on to today's rules, so
the shared rule for batch pull requests does not change. A forge that has no annotations answers
*not a timeout*. A job can print a line that looks like the annotation, but that can only earn a
retry and then a hold, never a pass.

**Record.** One new event, `queue_timeout`, raises the judgements schema to 21. It names the tested
commit, the entry and its head (none for a release-only train, which names its base and version),
each run with its attempt, the job names, and `held`. An event with `held: false` is one retry. It
is written before the forge is asked. An event with `held: true` is the hold. `replay` folds both,
so a driver built new each pass decides as one kept alive. `queue_retry` clears them.

**Deciding.** For a slot that timed out:

1. This run and attempt are already recorded: the retry was asked for and the forge does not show
   it yet. Ask again without a new event. The forge refuses to re-run a run that is running, and
   that refusal counts as started. After `queue.check_wait_minutes` this becomes a hold.
2. Fewer than two retries for this head: record one and re-run the jobs that did not succeed.
3. Otherwise, once every slot ahead is green: land those, record the hold and end the train. The
   slots behind it are built again in the next train.

A held entry is out of the queue at its head, as an ejected one is, but it has its own state
(`infrastructure hold: …`) and writes no hand-back. A timeout uses none of R13's rebuilds of the
merge-queue spec and starts no release retest.

**The operator's side.** The Need and the state are built from the event, so the board shows them
without reading the forge. The Need also says that a change which makes tests hang looks the same,
so the operator checks the named jobs before retrying. `fr triage queue retry` today acts only on a
halted queue. It also acts on infrastructure holds, and its preview lists what it would lift.

**Not changed.** A batch pull request's own CI before it joins the queue keeps its rule: one re-run
of a run that failed only on cancelled jobs, then a red hand-back.

### D. Documentation

The wave-driver page, the triage skill (its schema number too), `AGENTS.md` and the reference page
for the CLI describe the timeout hold, the retry verb and where shard timings come from.

## Design shape

```diff
  .github/workflows/ci.yml
    plan                          # reads suite-timings-v1-*, reports source and age
    test (1..10)                  # a cut-off shard uploads no timings
    split-check                   # + seals the timings and uploads suite-timings
+   store-timings                 # landed lane only: trusted run's timings -> main's cache
  scripts/
+   shard_timings.py              # seal, accept, choose
  .test_durations                 # refreshed from a green queue run
  tests/scenarios/
    fr-branch-convert-real-copy.sh, _fr_branch_says.py   # no per-commit git, caches open
+   ci-timings-handoff.sh         # queue timings reach a later plan, bad ones do not
+   queue-ci-timeouts.sh          # the timeout replay on a disposable forge
  packages/fr/src/fr/
    cli.py                        # command groups load when used
    triage/
+     ci_timeout.py               # is this red a confirmed timeout?
      model.py                    # + queue_timeout, judgements schema 21
      wave_queue.py               # folds retries and holds, plans them, states them
      queue_exec.py               # reads evidence, records a retry before asking for it
    commands/triage_queue_cmd.py  # retry lifts infrastructure holds
```

```mermaid
flowchart TD
  R[Candidate CI is red] --> E{Every failure explained by the time limit?}
  E -->|cannot be read| W[Wait, then ask the operator]
  E -->|no| N[Today's recovery]
  E -->|yes| B{Retries left for this head?}
  B -->|yes| T[Record, re-run on the same commit]
  T --> R2[Green lands, red is judged again]
  B -->|no| H[Infrastructure hold, others go on]
  H -->|operator retry or new head| Q[New candidate, own CI]
```

## Verification

strategy: candidate
gate: tester
settle.conflicts: report — batch ci-reliability: the wave driver owns this PR's mergeability
settle.ci: report — batch ci-reliability: the wave driver owns this PR's CI

- ci-timings-handoff: candidate — (R1-R4) `ci-timings-handoff.sh` seals, accepts, refuses and chooses timing files on fixtures, the landed lane included
- ci-slow-scenarios-halved: none — (R5-R9) only GitHub's runners can show it: the pull request publishes the medians of CI's own timing artifacts before and after, and the four tests themselves run in CI
- queue-ci-timeout-hold: candidate — (R10-R19) `queue-ci-timeouts.sh` replays the timeout pattern, a real failure, mixed results, a manual cancel, spent retries, a changed candidate and a restart on a disposable forge
- ci-timings-live: live — (R2, R4) the storing job runs only on a landing on `main`, so only a real landing can show a later plan reading a queue run's timings

## Test Plan

1. [tester] (rows: ci-timings-live) post-merge — operator-driven: after this change and one more
   pull request have landed through the queue, open a later CI run's `plan` job. Its notice names
   a queue run as the source, with that run's commit and an age, and not `.test_durations`.

## Out of scope

- Evidence before a pull request joins the queue (#2337), dependent checkouts (#2351) and worker
  budgets (#2352).
- The number of shards and every job time limit.
- The rule for a batch pull request's own cancelled CI.

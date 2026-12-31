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
| R6 | The cost of `test_fr_branch_convert_real_copy`, `test_placement_stealth`, `test_cutover_rehearsal` and `test_placement_quiet` is measured step by step. The pull request publishes the measurements, and for each test what it checks before and after: the checks its script makes and the `fr` commands it runs. |
| R7 | On GitHub's runners the real-copy test takes at most half its baseline time, and each of the other three takes at least 25% less than its baseline. The baseline and the result are each the median of at least three green runs, read from the same source: the test's figure in the shards' timing files. The pull request also shows the slowest shard before and after. A target that cannot be met without losing coverage is reported with its measurements and put to the operator. |
| R8 | The four tests keep what they prove: a real conversion of this repository's own branch, both placements, isolation, and every end-to-end step. No assertion is removed or relaxed, no test is dropped or skipped, no runner is added and no time limit is raised. |
| R9 | A speed-up in fr's own code changes no output, exit code or write of any command. |
| R10 | The queue calls a candidate's red CI a *confirmed timeout* only when every failure is explained by the job time limit: apart from the gate checks, the only checks that failed are jobs GitHub concluded as `timed_out`, and every job of those runs that concluded `cancelled` carries GitHub's own annotation that it exceeded its maximum execution time. At least one job timed out. A cancelled conclusion alone is never enough. |
| R11 | On a confirmed timeout the queue re-runs only the jobs that did not succeed, on the same commit. One pull-request head gets at most two such retries, so three runs. The count is in the queue's record. It survives a driver restart, a rebuild and a move of `main`, and starts again only for a new head or after the operator's retry. Only the front-most timed-out slot of a train is retried and counted. A slot behind it waits, because its combination holds the same entries. |
| R12 | One timed-out attempt is counted once and never retried twice, also when the driver stops between recording a retry and asking the forge for it. |
| R13 | When the retries are spent, or a re-run cannot be started in time, the queue sets the pull request aside as an *infrastructure hold*. It keeps its approval, no session is asked for a code fix, and no release is called at fault. The entries ahead of it land and the others go on without it. |
| R14 | The hold is shown wherever the queue's state is: the driver's output, the board, `fr triage queue list` and the pull request's queue comment. It names the run, the timed-out jobs, the number of attempts and the next action. |
| R15 | `fr triage queue retry` lifts infrastructure holds and gives each a fresh set of retries. A new head lifts its own hold. Either way the pull request joins a new candidate, which needs its own green CI. The same verb lifts a hold on a release. |
| R16 | A real test failure keeps today's recovery, also when a timeout happened beside it. So does a cancellation that is not a confirmed timeout, such as a manual one: neither uses up a timeout retry. When a newer run replaced a check on the same commit, only the newer one is judged. A retry recorded for a candidate that no longer stands is never asked for again. |
| R17 | While the evidence for a cancelled job cannot be read, the candidate waits: nothing is retried, set aside, handed back or landed on it. The operator is asked once that has lasted `queue.check_wait_minutes`. |
| R18 | A timeout is never a pass. A candidate lands only on the proofs that exist today, none of which is a timeout: its own green checks on its exact commit, or the merge-ref proof of the same tree. `split-check`, `coverage` and `ci-ok` gate what they gate today. |
| R19 | A release-only train that times out gets the same two retries. When they are spent the train ends with an infrastructure hold on the release and no release fault. No release-only train forms again on the same `main` until `fr triage queue retry`. The count is kept per version and base, so a moved `main` starts a new one. Ending this way neither adds to nor clears the count of release faults in a row. |

## Design

### A. Timings from the queue to the next plan (R1-R5)

GitHub lets a run read caches of its own ref and of the default branch only. A cache saved on
`fr-queue/**` is therefore invisible to every later run, and must be saved again from `main`.
Artifacts have no such boundary: a job with `actions: read` can download another run's.

`scripts/shard_timings.py` is new, stdlib only, and owns the sealed file:

`{schema: 1, run, attempt, sha, event, ref, measured_at, tests, durations: {<test>: <seconds>}}`

- `seal` runs in `split-check`, after `split_check.py check` passed, on a push to `main` or to
  `fr-queue/**`. It merges the shards' files with `split_check.merge` into the sealed form. The job
  uploads it as the artifact `suite-timings`, kept 7 days. The `merge` verb stays: it is how the
  committed `.test_durations` is refreshed by hand.
- `accept` decides whether a sealed file replaces the stored one. It checks the schema, that the
  run and commit are the expected ones, that `tests` equals the number of entries, and that every
  duration is a finite number of zero or more. It refuses a file not newer than the stored one. A
  refusal is a warning and exit 0, with no save.
- `choose` writes the plan's file from the stored timings, or from `.test_durations` with the
  reason. It prints one notice and a job summary line: source, run, commit, age and test count. For
  the committed file the age is that of its last commit, so `plan` checks out the full history: a
  shallow clone would call every file minutes old.

`ci.yml` changes:

- A new job `store-timings` runs only in the `landed` lane. It downloads `suite-timings` from
  `classify`'s `trusted_run`, restores the stored file, runs `accept`, and saves the result under
  `suite-timings-v1-<measuring run>-<attempt>`. It has `actions: read` and no write scope. `ci-ok`
  needs it like every other job. Its steps are `continue-on-error`, so the job succeeds with a
  warning when storing fails, and a landing stays green (R3).
- On a full run on `main`, `split-check` stores its own timings through the same `accept` and save
  steps, which are `continue-on-error` there too. Its check of the shards still fails the job.
- `plan` restores the prefix `suite-timings-v1-` and runs `choose`. The old `test-durations-*`
  entries hold no run, commit or time, so they are not read. Until the first landing after this
  change, plans use the refreshed committed file.
- A shard cut off by the time limit today uploads its untouched copy of the plan as its
  measurements. The upload gets `if: success()`. A shard that succeeded is not re-run, so each shard
  uploads once per run, whatever the number of attempts, and `split-check` cannot meet two files of
  one shard. Coverage files already behave this way.

Trust: a fork cannot push to `fr-queue/**`. `classify` already takes a run as `trusted_run` only
when it is a successful push run of this workflow on that prefix, for the exact commit that landed.
A pull request's run can write only a cache scoped to itself.

Two landings within seconds of each other could store the older file last. Landings are made one at
a time and minutes apart, and the next one corrects it, so nothing guards against this.

### B. The four slow tests (R6-R9)

Baseline from three green runs with ten shards (52752051283, 52843162631, 52889289214), in seconds,
from the shards' timing files. They count setup and teardown too, so they can be above the call
times the issue quotes from the log:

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
- Run the released fr's read beside the conversion. It gets a bare origin of its own, copied before
  the conversion starts, because the conversion pushes to the origin both clones share today. The
  script waits for the read, fails when it fails, and checks that its origin still holds the old tip.
- Remove repeated work inside the conversion check and the debt report where the profile shows it.
  `old_layout.py` is pinned by its hash and is not edited.

The other three tests start about 66 to 90 `fr` processes each, and nearly all their time is in
them: 295 of 304 s for `placement-quiet`, about 3.9 s per call on the same host. `fr --version`
takes 0.67 s, of which 0.53 s is importing every command module. `fr.cli` therefore loads a command
group's module when that group is used. The root group's `commands` stays a complete
mapping: it knows every name, and reading an entry loads it. So the readers that walk it see the
whole tree: the verb lookup that feeds the artifact trigger and the placement mode, `fr skills`,
`scripts/sync-readme.py` and the tests of the command tree. Those tests also assert the full list of
names. Modules imported for their side effect (`run dod`, `run ready`) load with the group they
extend, and the callback of `acceptance` stays. Help, completion and exit codes do not change. That is not enough for the target, so the commands these scripts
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
2. A slot ahead timed out too: wait for that one. Nothing is recorded for this slot.
3. Fewer than two retries for this head: record one and re-run the jobs that did not succeed.
4. Otherwise, once every slot ahead is green: land those, record the hold and end the train. The
   slots behind it are built again in the next train.

A held entry is out of the queue at its head, as an ejected one is, but it has its own state
(`infrastructure hold: …`) and writes no hand-back. A timeout uses none of the queue's
rebuilds and starts no release retest. The count belongs to the head, not to the combination: the
operator chose that it survives a rebuild. `replay` keeps a hold on a release by version and base,
and forming a release-only train reads it.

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
    plan                          # full history; reads suite-timings-v1-*, reports source and age
    test (1..10)                  # a cut-off shard uploads no timings
    split-check                   # + seals and uploads suite-timings; a full main run stores them
+   store-timings                 # landed lane only: trusted run's timings -> main's cache
  scripts/
+   shard_timings.py              # seal, accept, choose
  .test_durations                 # refreshed from a green queue run
  tests/scenarios/
    fr-branch-convert-real-copy.sh, _fr_branch_says.py   # no per-commit git, caches open
+   ci-timings-handoff.sh         # queue timings reach a later plan, bad ones do not
+   queue-ci-timeouts.sh          # the timeout replay on a disposable forge
  packages/fr/src/fr/
    cli.py                        # command groups load when used; `commands` stays complete
    triage/
+     ci_timeout.py               # is this red a confirmed timeout?
      model.py                    # + queue_timeout, judgements schema 21
      wave_queue.py               # folds retries and holds, plans them, states them
      queue_exec.py               # reads evidence, records a retry before asking for it
    commands/triage_queue_cmd.py  # retry lifts infrastructure holds
  tests/
    integration/test_scenarios.py                               # + the two new scenarios
    unit/test_ci_split_workflow.py, test_ci_lanes_workflow.py   # the changed workflow pins
    unit/                                                       # tree tests assert every name
  docs/explainers/fr-wave-driver.md, docs/reference/cli.md, AGENTS.md
  plugins/super-fr/skills/fr-triage/SKILL.md                    # and its mirrors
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

- ci-timings-handoff: candidate — (R1-R5) `ci-timings-handoff.sh` seals, accepts, refuses and chooses timing files on fixtures, the landed lane included; the pull request names the run the refreshed `.test_durations` came from
- ci-slow-scenarios-halved: none — (R6-R9) a walk runs on the operator's host, and only GitHub's runners can show the target the operator set: the four tests run in the pull request's CI, and the row becomes `ci` only with the run ids and medians in its notes
- queue-ci-timeout-hold: candidate — (R10-R19) `queue-ci-timeouts.sh` replays the timeout pattern, a real failure, mixed results, a manual cancel, spent retries, two slots timing out together, a replaced run, a changed candidate and a restart on a disposable forge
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

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-ci-reliability--ci-reliability | `derio-net/super-fr` | `2026-12-batch-ci-reliability--ci-reliability` | — |

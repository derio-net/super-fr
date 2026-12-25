---
fr_schema: 4
---
# Small wave driver fixes

Eight small defects of the wave driver and its neighbours (super-fr#1826, #1827, #2070, #1864,
#1801, #1802, #2179, #2194), each confirmed on `main` at v11.5.4. None shares a cause with
another; they share the modules, so they land as one pull request.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | When a batch is finished, the driver closes every session it started for the batch: the batch's, its close-out's, and each fresh conflict (`run/conflict-<batch>-<n>`) and archive-conflict (`run/archive-conflict-<batch>-<n>`) session its events record. The rule does not change: only a finished batch, only a session the runner reports live, and one still working or blocked is left open and tried again on the next pass. (#1826) |
| R2 | Each of those sessions is looked up and closed through the runner it was started on: for a conflict session the runner of the dispatch before its event, for an archive-conflict session the runner of the close-out before its event, or, when that close-out was made by hand, the runner the driver starts such a session on. (#1826) |
| R3 | Version drift re-homes a run whose session is `idle` or `done`, by the one rule the hand-backs use (`takes_message`). A session that is working, blocked, absent or unknown is not re-homed. (#1827) |
| R4 | `cited_paths` does not return the repository of an issue citation `owner/repo#<n>`, nor a bare `owner/repo` when the same text cites it with a number or the scope collects it, compared without case. (#2070) |
| R5 | `cited_paths` does not return a remote-tracking ref, `origin/<branch>`, when it has no file extension. (#2070) |
| R6 | `cited_paths` still returns every other token with a slash or a known file extension: a two-component directory no rule above names (`docs/fr`), and a file followed by a number sign (`docs/x.md#12`). (#2070) |
| R7 | One `fr triage batch drive --once --yes` resolves the working directory's clone at most once. The looping command its single-pass notice prints names the clone the driver itself uses. (#1864) |
| R8 | Every time the driver writes comes from its clock port: the `post_merge` event of the other batches a landing covered, the time of a recorded stop, and the merge queue's events. A test fails when a driver module reads the system clock itself. (#1801) |
| R9 | The drive-pass boundary test also covers the functions of `operator_entries.py` that take the driver, and sees a refusal made through `driver.ports.fail`. (#1802) |
| R10 | `fr placement move`, `fr placement convert` and the adopt-quiet inventory read a cached triage scope only when it covers the product repo, or when fr cannot tell whether it does. (#2179) |
| R11 | A state repo of a covering scope that cannot be read still refuses, whatever the cause: a 404 does not prove a deletion. In `move` and `convert` the refusal names each cached scope directory that recorded that state repo, and says that, if the state repo is gone for good, moving that directory out of the triage cache ends fr's reading of the scope on this host and keeps its files, and that `fr triage scope retire <id> --yes` releases its claims. When the product's own settings declare the state repo, the refusal names the `triage.state_repo` setting instead. The adopt-quiet inventory reads the remotes itself and refuses with its own codes, as before. (#2179) |
| R12 | A paced pass reads a repo whose merge queue record or queue requests, in this scope, changed since the last planned pass that read it, whatever the pass's kind and whoever wrote the change. Below the quota floor such a pass is an essential-only one, so it dispatches nothing. So `fr triage queue release --retry`, `release --version`, `retry`, `add` and `remove` act on the driver's next pass, and not up to 15 minutes later. (#2194) |
| R13 | A change is spent only by a pass that read the repo and finished. A pass that carried or skipped the repo, could not read its placement or fetch its clone, or failed leaves it owed. A repo that was read but whose queue cannot run (no clone given, a held queue) spends it, so it is not read for ever. And a drive does not report itself done while a release retry is owed that way. (#2194) |
| R14 | While a train that holds pull requests is open, the checks of each of its slots' commits are among the driver's probes, and so are those of its pull requests' heads, where the CI that `queue.trust_merge_ref` accepts reports. So the first pass after a result lands the train or hands it back. The repo of such a train is read by an essential-only pass too, when a probe of it changed. (#2194) |
| R14a | Work on a queue that a pass planned or resumed and that did not go through (a build, a slot's push, a landing, or a landing the pass had to pause) is tried again on the next pass. After ten tries in a row with no change of the queue the repo waits for the next full pass, so work that can never succeed is not tried on every pass. (#2194) |
| R15 | With no train open and no queue change, a pass sends the same probes as before and stays quiet as before. The kanban watch, which runs no queue, gains no probe and no read. (#2194) |

## Design

### Sessions of a finished batch (R1, R2)

`handback_rules.fresh_sessions(repo, batch)` reads the batch's events in order and returns
`(item id, runner)` for each `conflict` and `archive_conflict` event delivered `fresh`, numbered as
the driver numbered them when it started them: over the whole batch, not per dispatch. The runner
is `None` when the event before it names none (a close-out made by hand). `_hand_back_archive` then
starts the session on the runner `_launch` resolves, which may not be the last dispatch's.

Two callers use it. `ReadsMixin._sessions` adds a probe per entry under its runner, and for `None`
under the one `_launch` resolves, by the same rule as the starter; a launch that cannot be resolved
skips that one session, never the pass. So the runner's answer decides what is live, as for the two ids of
today. Step 5 of `drive_pass` adds the ids to `items`, which it already filters by `snap.sessions`.
Closing, and the report of a busy or failed close, are unchanged.

### Drift (R3)

`plan_drift` asks `takes_message(rv.status)` where it compared with `"idle"`. The module docstring
says so.

### Cited paths (R4, R5, R6)

`cited_paths(text, repos=())` removes URLs, then issue citations, then matches paths, then drops
the bare names it knows to be repositories and the `origin/` refs. A citation is
`<owner>/<repo>#<digits>` that is not the tail of a longer path and whose last component has none
of the file extensions `_PATH` already lists. `repos` is the scope's `facts.repos`; `suggest` and
`wave_overlap.expected_paths` pass it. An `origin/` token is dropped when its last component has
none of those extensions.

### One clone lookup (R7)

`batch_drive_command` builds the driver first, then the single-pass guard, whose looping command
takes the scope repo's path from `driver.checkout_paths`. `default_clone` puts it there only when
its origin is the scope's repo, so the notice stops naming a clone the driver would refuse.
`quiet_toplevel` and `_names_repo` lose their last caller and go.

### The clock port (R8)

`wave_driver_recovery._post_merge` stamps the other batches' events with `ports.now()`: it has
their ids only, and `event_writer` already moves an event older than the batch's last up to it.
`wave_driver_archive` and `wave_driver_execute` stamp a stop with `ports.now()`. `_queue_executor`
passes `ports.now` as `QueuePorts.now`, which defaults to the system clock today. The command's
`_now_after` reads the module's `_now`, so both clock ports are one clock. The test reads the syntax tree of
`wave_driver*.py` and `operator_entries.py` and refuses `datetime.now`, `datetime.utcnow` and
`time.time`.

### The boundary test (R9)

`operator_entries.py` joins `SOURCES`. In it a top-level function is guarded when it has a
parameter named `driver`, so a new one is covered without a list. `_is_ports_fail` matches `ports.fail`, and
`<name>.ports.fail` for `self` and `driver`.

### Which cached scopes count (R10, R11)

A cache directory is named by `Scope.name`: `<owner>--<repo>`, `<owner>`, or a group's
`<owner>--<repo>` parts joined by `+`. A group's name over 80 characters is cut and ends in a
hash. A copy set aside by the move to the cache carries `.pre-s1`, or `.pre-s1-<n>` for a later one, after
the name, and counts as its scope. `move_blockers.covers(directory, repo)` answers:

1. yes, when the name says so: the repo, its owner, or one of the group's parts;
2. else what the directory's `facts.json` says, when its `kind`, `scope` and `repos` can be read
   (yes when it lists the repo, or is the owner's): this keeps a directory with another name
   covered;
3. else no when the name is whole, and unknown when it was cut.

`cache_dirs(repo)` returns the directories whose answer is yes or unknown, so every reader of it is
narrowed at once. `cached_state_repos` returns each state repo with the directories that recorded
it, which `busy` uses for R11's message. Nothing else about a refusal changes: an unreadable
`judgements.yaml` or `scope-durable.yaml` of a covering scope, or an unreadable `origin`, refuses as
before.

### Waking for the queue (R12 to R15)

`probe.queue_marks(judgements, scope)` gives, per repo, a digest of this scope's queue records and
queue requests for it. `plan_paced_pass` computes it from the judgements it plans on and passes it
to `Pacer.plan`, which reads the repos whose mark differs from the one in `pacing.json`; they join
the repos a pass always reads (`closing`, `deadline`, `releasing`). The marks travel on the
`PassPlan`. `record_summary` stores them for the repos the pass read, and keeps the old mark of the
others. Unread is one set for both users, `_record_pass` and `_settled`: the repos the collect
carried, those in `facts.skipped`, and those whose placement memo is `UNREAD`, which is also what a
failed fetch of the clone leaves. The digest is of the plan's judgements, so an operator's
write during a pass is seen by the next one. The driver's own events count too: a pass
that writes queue events is followed by one more read of the repo, and by a quiet pass when that
one writes nothing. A test pins both. A `pacing.json` with no marks reads each repo that has a queue once.

A mark is chosen over the time of the retry because a retry written on another host arrives with an
older time than the last pass, and over a test for an unanswered retry because the release program
may answer that nothing is owed, which writes no event: such a retry would be read for ever.

A try that failed moves no check and may write no event, so the marks and the probes cannot wake
the next pass. The driver therefore notes a repo when its plan held queue work (`_queue_gate`, seen
before the pass may hold it), when `gate` left a `post_merge` or a read-back unfinished, when
`resume` did anything, or when its queue, its default branch or the rules that protect its
configuration could not be read (a refusal for unprotected configuration counts as well, since the
driver cannot tell the two apart there). The same holds for the other reads a landing waits on: an
entry's pull request, a merge-ref proof and its two rules, the patch-id and the succession check an
approval is judged by, who added its label and when the branch was pushed, an entry's lineage, and
the merged pull requests that wait on a gate. An approval that fr refused to record is no approval
anywhere else in the pass: the snapshot asks the same rule, so its batch does not enter the queue.
The other reads of this kind are an approved pull request's run cursor and plan, the repo's `ci none`
declaration, the checks its default branch requires and, for a preapproval, the login and the
settings fr writes under. This list is closed: any other failed read is made again by
the next pass that reads the repo, at the latest the full pass, as before.

Below the quota floor no pass is a full one, so the pass that read every live repo in its place now
counts for the 15 minutes. Without that, every later low-quota pass read them all again. `record_summary`
counts the passes in a row per repo in `pacing.json` (`retrying`: the queue mark and the count), and
the next pass reads the repos below `QUEUE_TRIES` (10). The count is on disk because the cloud
driver is a new process on every pass. It starts again when the mark changes, goes when a pass that
read the repo left nothing to do, and stands when the pass only carried the repo. Work that went
through wrote an event, so its extra read is the one the mark asks for anyway. The question whether
a release is owed is not such work: `releasing` holds it. Nor is a trial merge, which holds nothing
back when it cannot run. A lasting refusal, such as a missing
`queue.ci`, notes nothing.

`_settled` counts a repo among the owed releases also when its queue mark is unspent and its last
release event is a retry (`Replay.retried`, cleared by a train opened or a slot built after it, a
release train, a block, a refusal or a cancel) and the repo was not read. It is then pending, and after
`RELEASE_TRIES` passes the operator's, as any other release that cannot be built.

`probe.train_tips(judgements, scope)` gives, per repo whose current record has an open train
(`Replay.train`), the tips of its standing slots and the heads of their members. `probe_set` adds
`checks_probes` for those it does not probe already, and
`Pacer.plan` adds their repos to the live ones an essential-only pass may read. A release-only
train adds none: its repo is read on every pass already (`releasing_repos`). The board passes
neither marks nor tips.

## Design shape

```diff
  packages/fr/src/fr/triage/
~   handback_rules.py         # fresh_sessions: the conflict sessions a batch's events record
~   batch_drive.py            # step 5 closes them too
~   drift.py                  # an idle or done session is re-homed
~   batch.py                  # cited_paths: no issue citation, known repo or origin/ ref
~   wave_overlap.py           # passes the scope's repos to it
~   checkouts.py              # quiet_toplevel goes
~   move_blockers.py          # covers: only the scopes that cover the product are read
~   probe.py                  # queue_marks, train_tips
~   pacing.py                 # reads a repo whose mark changed; stores the marks of what it read
~   pacing_state.py           # the marks in pacing.json
~   wave_queue.py             # Replay.retried
~   wave_driver_reads.py      # probes the fresh sessions on their runners
~   wave_driver_queue.py      # an unread retry is owed; the executor's clock
~   wave_driver_execute.py    # hands _settled and _record_pass the pass plan and what was read
~   wave_driver_ports.py      # their protocol stubs
~   wave_driver_{archive,execute,recovery}.py  # the clock port
  packages/fr/src/fr/commands/
~   triage_batch_cmd.py       # the notice names the driver's own clone; _now_after reads _now
~   triage_cmd.py             # plan_paced_pass hands over marks and tips
~ tests/unit/test_tripwire_drive_pass_boundary.py  # operator_entries.py; no system clock
```

```text
paced pass, forge unchanged, last full pass under 15 minutes old:
  no queue change, no open train   -> quiet, the same probes as before
  the repo's queue mark changed    -> partial: reads that repo, plans its queue
  a train slot's checks changed    -> partial: lands the train or hands it back
```

## Verification

- finished-batch-closes-conflict-sessions: none — driver logic on a fake runner; the regression tests in CI verify it
- drift-rehomes-done-sessions: none — a pure decision; the regression tests in CI verify it
- issue-citations-are-not-paths: none — a pure function and the lines it feeds; the regression tests in CI verify it
- unrelated-scope-never-blocks-a-move: none — the reader runs over a temporary cache and local git remotes; the regression tests in CI verify it
- queue-change-wakes-the-driver: none — the fake drive plays the passes and the clock; the regression tests in CI verify it
- train-result-wakes-the-driver: none — the fake drive plays the passes and the clock; the regression tests in CI verify it

gate: developer

R7, R8 and R9 change no behaviour a user sees, so they have tests and no row. Nothing here needs a
step after the merge, so there is no Test Plan.

Where the plan and this spec differ, the spec holds.

## Out of scope

- Documentation of the placements beyond the section of `docs/explainers/fr-triage.md` on what blocks
  a placement move, which gains R11's remedy.
- Reading the default branch's own commit in the probes.
- Closing sessions that no event of the batch records.
- `fr triage` commands that read the system clock outside the driver's modules.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-driver-fixes--driver-fixes | `derio-net/super-fr` | `2026-12-batch-driver-fixes--driver-fixes` | — |

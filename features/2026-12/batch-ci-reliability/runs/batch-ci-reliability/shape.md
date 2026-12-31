```diff
  .github/workflows/ci.yml
    plan                     # full history; reads suite-timings-v1-*, says source, run and age
    test (1..10)             # uploads its timings only when it succeeded
    split-check              # + seals the checked timings, uploads suite-timings (queue and main)
+   store-timings            # landed lane, or a full main push: into main's cache; never red
  scripts/
+   shard_timings.py         # seal, accept, choose: one validator, any doubt keeps the stored file
    ci_lane.py               # a bad store-timings is named, not failed, in landed and full
  .test_durations            # rebuilt from queue run 52889289214
  packages/fr/src/fr/
    cli.py                   # a command group loads when used; `commands` stays complete
    settings/load.py         # a commit's settings file is read from git once
    artifacts/runner.py, clean_index.py, debt/engine.py, placement/convert_check.py
                             # the conversion check migrates each text and checks each name once
    triage/
+     ci_timeout.py          # is this red a confirmed timeout, not one, or unread?
+     queue_timeout.py       # retries, asks and holds: the fold, the next step, the words
      model.py               # + queue_timeout, judgements schema 22
      queue_exec.py          # reads the evidence, records a retry, then asks the forge
      wave_queue.py          # folds and plans them; state `infrastructure hold`
      queue_facts.py, wave_driver_queue.py   # how long evidence was unread, in the record
      queue_record.py, readiness.py, queue_comment.py
    commands/triage_queue_cmd.py   # retry also lifts holds that stand
  tests/scenarios/
    fr-branch-convert-real-copy.sh, _fr_branch.sh, _fr_branch_says.py
                             # no git per commit; caches open; released read beside the conversion
+   ci-timings-handoff.sh, _ci_step.py
+   queue-ci-timeouts.sh, _queue_timeouts.py
```

```text
timings:  queue run green -> sealed artifact -> landing -> main's cache -> every later plan
                                                          in doubt: .test_durations, with the reason

a candidate's CI is red
  evidence unread             -> wait, land nothing; ask the operator after check_wait_minutes
  not a confirmed timeout     -> today's recovery
  confirmed timeout
    a slot ahead timed out    -> wait for that one
    fewer than 2 retries      -> record, ask the forge, record the answer; same commit
    2 retries spent, or the re-run never started
                              -> land the green slots ahead, hold this one, go on without it
                                 lifted by a new head or `fr triage queue retry`: new candidate, own CI
```

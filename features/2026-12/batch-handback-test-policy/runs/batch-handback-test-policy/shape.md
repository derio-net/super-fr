```text
.fr/ci.yaml (protected configuration branch of the PR's repo)
      |
fr.run.ci_evidence.suite_policy                  <- the one reader
      |-- fr.run.brief.tests_brief               phase and deliver briefs, same output as before
      `-- WaveDriver._suite_policy(repo)         read after "is this session mine?", before any send
            |
            |-- SuitePolicy | None --> triage/recovery_tests (words)
            |        |-- conflict_brief   eject, reissue, early conflict, fresh session
            |        |-- carry_brief
            |        `-- red_brief
            |
            `-- PolicyUnreadError: nothing sent, nothing recorded, the repo is read again next pass
                     |-- early conflict     _probe_conflict    \
                     |-- red warning        _act                \ _policy_held: reason once per
                     |-- owed hand-back     _eject_handback     / kind, head and stable cause
                     |-- ejection           _queue_hand_back   /  "ejected; its hand-back is held: ..."
                     |-- reissue, carry     QueueExecutor.execute   reason once; line in `quiet`
                     `-- the pages          DriverVerdicts.policy_unread -> "Hand-back owed" row

packages/fr/src/fr/
  run/ci_evidence.py               + SuitePolicy, FastTierBaseError, suite_policy
  run/brief.py                     ~ tests_brief calls suite_policy
  settle/managed.py                + MERGE_TARGET_CI_SENTENCE
  triage/recovery_tests.py         + the wording, PolicyUnreadError
  triage/queue_handback.py         ~ the three briefs take tests=; red_brief moved here
  triage/batch_dispatch.py         ~ re-exports red_brief
  triage/wave_driver_recovery.py   ~ _suite_policy, _policy_held; briefs built after the runner check
  triage/wave_driver_execute.py    ~ red warning and owed hand-back report a hold
  triage/operator_entries.py       ~ carry_hand_back passes its brief to be built later
  triage/wave_driver_queue.py      ~ a held eject says why on its line
  triage/queue_exec.py             ~ a held reissue or carry: said once, not acted
  triage/{approval,board_reads,batch_drive,wave_driver_snapshot,views}.py
                                   ~ policy_unread, from the driver to the owed row
docs/explainers/fr-wave-driver.md  ~ what a handed-back worker runs, and the hold
docs/herdr-control-sessions.md     ~ the owed row names an unread policy
tests/scenarios/handback-test-policy.sh  + the installed driver against a fake forge
```

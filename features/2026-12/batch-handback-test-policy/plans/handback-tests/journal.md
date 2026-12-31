<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-handback-test-policy--handback-tests

<!-- fr:journal kind=decision scope=plan id=p1-red-eject-reason created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-red-eject-reason · decision · A red ejection whose policy cannot be read gives the reason on its eject line (phase 1)

The Design's table catches the unread policy in `QueueExecutor._eject` ("ejected; its
hand-back is held") and in `_red_hand_back`. A conflict ejection reaches `_hand_back`,
which raises, so `_eject` says only that the hand-back is held and the owed retry gives
the reason. A red ejection reaches `_red_hand_back` through `_recover`, which catches it
itself as the table says: its eject line carries the reason once (`_said_once`, keyed by
head and reason) and the owed retry of the next pass then says nothing new. The reason
is still said once and nothing is sent or recorded; only the line it is said on differs.

<!-- fr:journal kind=decision scope=plan id=p1-held-handback-name created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-held-handback-name · decision · The held line's helper is `held_handback`, not `held_line` (phase 1)

`fr.triage.claims.held_line` already exists and `wave_driver_execute` imports it, so the
one helper that words a held hand-back (P1.T3.S3) is `recovery_tests.held_handback`.

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-redispatch-created-at created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-scenario-redispatch-created-at · discovery · A dispatch after the PR was opened detaches the PR, so the scenario's forge serves its created_at (phase 1)

`batch.of_dispatch` reads a PR opened before the latest dispatch as an earlier one's, so
a new dispatch event per phase (the fresh budget the spec asks for) left the batch with
no PR. The base fake of merge-train-label-gate now writes the world's `pr.created_at`
over the captured one, and the scenario sets it to the new dispatch's time. It also
gained `pr.conflicting` (`mergeable: false`, `dirty`).

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-once-per-driver created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-scenario-once-per-driver · discovery · Once per head and reason is per driver process, so the unread phase runs the loop (phase 1)

The driver's once-memory (`reported`, the queue's `warned`) lives in the process, so two
`--once` passes each say the reason. The scenario's unread phase runs `drive --yes
--interval 1` until two passes printed their summary, then stops it, and counts the
reason once per hand-back over both.

<!-- fr:journal kind=discovery scope=plan id=p1-patch-target-moved created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-patch-target-moved · discovery · test_run_verdict_brief patches remote_default_ref where suite_policy reads it (phase 1)

`suite_policy` imports `remote_default_ref` into `fr.run.ci_evidence`, so the three
patches of `fr.git.remote_default_ref` in tests/unit/test_run_verdict_brief.py now name
`fr.run.ci_evidence.remote_default_ref`; nothing else in those tests changed. The shared
`DriveCheckout` fixture clone got one empty commit, as P1.T3.S1 says.

<!-- fr:journal kind=discovery scope=plan id=p1-acceptance-by-verb created=2026-12-31T19:33:20+00:00 phase=1 -->
### p1-acceptance-by-verb · discovery · This step's record may not carry acceptance rows, so both moved by fr acceptance set-status (phase 1)

`implement-phase` of fr-goal-light@2 emits `journal:plan` and `plan:ticks`, so its
record's allowed sections are ticks, refactor, journal, resolves, evidence and outcome
(`fr.record.model.allowed_sections`): an `acceptance:` section would refuse the resolve.
handback-test-policy-brief and handback-test-policy-unread were moved to `ci` with their
unit and int levels by `fr acceptance set-status` on the fr branch instead, after the
scenario passed on the installed candidate
(`pytest -m "" tests/integration/test_scenarios.py -k handback_test_policy`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T19:33:20+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario is the phase's outer test and the page and change file are data: nothing of code to clean beyond what tasks 1 to 3 refactored

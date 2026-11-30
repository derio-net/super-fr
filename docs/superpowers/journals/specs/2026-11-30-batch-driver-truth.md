<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-truth

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-30T09:10:59+00:00 input=true -->
### brief · discovery · Batch driver-truth brief (super-fr#1821, #1822, #1823)

/fr-goal batch driver-truth. Batch title: Wave driver: one in-flight cap, hand-backs that
reach the session, herdr done read as idle.
#1821 wave driver: planner and executor count the in-flight cap differently, so planned
dispatches are refused every pass. Planner (batch_drive.py step 4) leaves R36-waiting
delivered PRs out of the cap; the executor (wave_driver_execute.py:253) counts every
LIVE_STAGES batch. Each pass plans dispatches the executor refuses: wave 28 never starts.
#1822 wave driver: hand-backs address the herdr agent by name, which restarts drop; a
failed hand-back after an eject is never retried. Status read by tab label, prompt sent by
agent name (fr_herdr/runner.py:288,290); restarts drop the name (restart.py _start_named
fallback). An eject's failed hand-back is never retried (queue_exec._eject). #1789 sat idle ~28h.
#1823 wave driver: herdr's 'done' (turn finished, pane unfocused) is read as no session, so
red and conflict hand-backs are dropped. red_decision maps herdr done to needs_you
(handback_rules.py:137; conflict path wave_driver_recovery.py:179,392) and records
delivered: none, so the head is skipped for good. Also red hand-backs fire before deliver.
Delivery: branch feat/batch-driver-truth, one draft PR closing all three; no member issue
as a phase tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop).

<!-- fr:journal kind=decision scope=spec id=q-red-timing created=2026-11-30T09:10:59+00:00 decided_by=operator -->
### q-red-timing · decision · Red hand-back only after deliver

Operator: hand back a red PR when the cursor at that head is deliver-done or no cursor names the branch; mid-run: a warning, no event; unread/stale/no-clone: wait, retried next pass. (R5)

<!-- fr:journal kind=decision scope=spec id=q-herdr-target created=2026-11-30T09:10:59+00:00 decided_by=operator -->
### q-herdr-target · decision · herdr: message by pane, and rename after restart

Operator: message() prompts the pane hosting the agent in the item's labelled tab; restart re-applies the name after its fallback start. (R6, R7)

<!-- fr:journal kind=decision scope=spec id=q-eject-retry created=2026-11-30T09:10:59+00:00 decided_by=operator -->
### q-eject-retry · decision · Eject hand-back owed as a new event

Operator chose an explicit handback_owed event (judgements schema 15) over deriving it from existing events or a Need only. (R8-R11)

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-11-30T09:10:59+00:00 decided_by=operator -->
### q-verification · decision · candidate + one live row

Operator: run strategy candidate; CI rows none; herdr-handback-live walked post-merge on the real driver.

<!-- fr:journal kind=decision scope=spec id=q-gate created=2026-11-30T09:10:59+00:00 decided_by=operator -->
### q-gate · decision · Gate tester on the live row

Operator: tester holds the close-out until herdr-handback-live is walked.

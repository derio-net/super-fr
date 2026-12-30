<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-worker-capacity

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-30T12:33:59+00:00 input=true -->
### brief · discovery · Batch worker-capacity: super-fr#2352, separate active worker capacity from the outstanding PR budget

Batch title: Separate active worker capacity from the outstanding PR budget.
super-fr#2352 "Wave driver: separate active worker capacity from the limit on outstanding batches and PRs".
Wave 40 blocked #2351 at five unmerged batches with one worker working. cap_occupants counts by stage
across the scope, not worker activity, including deferred #2289 outside the selection.
Note: Separate active worker and outstanding work limits, explain both on the board, preserve host
admission and prerequisite holds, and test resumed work and restart. Coordinate the shared dispatch
boundary with #2351.
Rationale: Reproduce the five-batch wave 40 hold in a disposable fixture. Distinguish active sessions,
outstanding batches and host limits, including renewed work, uncertain activity and restarts. Explain each
admission decision in the driver and board. Keep prerequisite proof independent and preserve gates. Never
change live waves to test this. Leave the PR draft; do not approve or merge.
Issue acceptance: with active capacity and outstanding budget available, the sixth independent batch starts
exactly once. Exercise each limit independently, host refusal, unknown activity, a deferred batch,
reactivation/rework and driver restart. Show a dependent batch still waits for its prerequisites. No live
wave mutations in tests. Do not treat unreadable evidence as spare capacity. Keep genuine active work
counted even outside a selection. #2351 and #2189 are related but distinct.

<!-- fr:journal kind=decision scope=spec id=q1-options created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q1-options · decision · --max-inflight keeps its meaning (outstanding, default 4); new --max-workers defaults to it

Question 1. Offered against raising the defaults to 8 and 4, and against giving --max-inflight the worker meaning. Nothing loosens on upgrade. Spec R1.

<!-- fr:journal kind=decision scope=spec id=q2-blocked-holds created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q2-blocked-holds · decision · A worker blocked on the operator's answer holds its worker slot

Question 2. It resumes when answered, with no driver in between. Spec R3.

<!-- fr:journal kind=decision scope=spec id=q3-idle-free created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q3-idle-free · decision · An idle worker frees its slot, delivered or not; unknown or unread keeps it

Question 3. If it resumes it counts again from the next read. Spec R4.

<!-- fr:journal kind=decision scope=spec id=q4-rework-first created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q4-rework-first · decision · A hand-back is sent at once and takes a slot before any new batch

Question 4. The count can pass the limit by the rework; new starts wait. Spec R6.

<!-- fr:journal kind=decision scope=spec id=q5-selection created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q5-selection · decision · The outstanding limit counts only the batches this drive selected

Question 5. The operator chose this over counting the whole scope. A batch outside the selection counts only while its worker is active, against the worker limit. Spec R2, R3.

<!-- fr:journal kind=decision scope=spec id=q6-host-separate created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q6-host-separate · decision · Reserving in the host's capacity ledger stays with super-fr#2189

Question 6. A runner that refuses or fails to start is its own cause, uses no slot and is tried again. Spec R10.

<!-- fr:journal kind=decision scope=spec id=q7-candidate created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q7-candidate · decision · Verified by a candidate scenario on a disposable scope; no post-merge gate

Question 7. Spec Verification.

<!-- fr:journal kind=decision scope=spec id=light-path created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### light-path · decision · One agentic phase, so the run uses fr-goal-light

The two counts, their evidence, their words and the pages are one rule in one module: no part can be reviewed or shipped alone.

<!-- fr:journal kind=finding scope=spec id=first-review-1 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-1 · finding [open] (reviewer: in scope) · R2's selection drops selected in-flight batches of an unread repo, so the outstanding limit over-admits

check: codebase
target: spec
evidence: spec R2, Design "What counts"; packages/fr/src/fr/triage/wave_driver_snapshot.py:138-145,389; batch_drive.py:1014-1024
scope: this change makes the outstanding count depend on `Snapshot.selected`; today's cap ignores the selection
`Snapshot.selected` is the drive's batches minus the ones whose repo collect skipped or has no clone (`chosen = [b for b in chosen if repos.get(b.id) not in unread]`, then `selected=frozenset(ids)`). The comment there (gh#921) relies on the cap counting those batches because `cap_occupants` reads every batch. If R2 counts only `selected`, a pass where one repo's collect fails stops counting that repo's dispatched or pr-open batches, and starts more batches elsewhere than `--max-inflight` allows. R2 should count the drive's own selection (`named` or the default selection), the left-out batches included. The plan should add a unit test with one repo skipped.

<!-- fr:journal kind=finding scope=spec id=first-review-2 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-2 · finding [open] (reviewer: in scope) · A planned start the runner refuses keeps its slot for that pass and holds the batches behind it

check: consistency
target: spec
evidence: spec R10, Design "Planner and executor" ("adds each planned start to both sets"); batch_drive.py:1319-1335; wave_driver_execute.py:791-829
scope: R10 promises the refused start uses no slot, and this design breaks that within the pass
The planner fills both sets with its planned starts before any runner is asked. When the executor's `preflight` refusal or `dispatch` raise leaves a start undone, every batch the planner held behind it was already reported "limit full", and those batches stay unstarted. A runner that refuses on every pass (it is down, say) at the head of the dispatch order therefore starves the batches behind it indefinitely, and they are shown as held by a full limit. That contradicts R10 ("uses no slot, is never shown as a full limit"). The spec should say what happens to a slot a refused start leaves. For example, the plan carries the batches a limit held, in order, and the executor starts the next one. A test should cover it.

<!-- fr:journal kind=finding scope=spec id=first-review-3 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-3 · finding [open] (reviewer: in scope) · The drift re-home starts work in idle sessions after the pass dispatched, and nothing counts it

check: codebase
target: spec
evidence: spec R7, Design "What counts" (5-minute event list); wave_driver_execute.py:401-403 (`self._drift(facts, snap)` after the action loop); wave_driver_recovery.py:647 (`runner.rehome(item, rehome.brief)`)
scope: R7 promises no pass starts more workers than the limits allow; the spec does not name this activation site
`_drift` asks idle or done sessions of live batches to re-home with a brief, which is new work for a worker. It runs after the pass's dispatches and records only in the drift ledger, never as a batch event. Neither the executor's count nor the 5-minute case (dispatch, conflict, archive_conflict, red_handback, replacement) sees it. A pass can fill the worker limit and then re-activate more workers, and the next read may not list them yet. The spec should treat a re-home like a hand-back (R6), with an event the 5-minute case reads or by reading the drift ledger. Or it should run drift before dispatch and count it.

<!-- fr:journal kind=finding scope=spec id=first-review-4 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-4 · finding [open] (reviewer: in scope) · archive_conflict is in the 5-minute event list, but it only happens on landed batches, which the table says never count in that case

check: consistency
target: spec
evidence: spec R3, R5, R6, "What counts" table and event list; wave_driver_archive.py:103-120; model.py:1577-1594 ("handed it to the close-out")
scope: the spec's own rule is self-contradictory
An archive conflict is handed to the close-out of a landed (not in flight) batch. The table's "not in flight" column says "started or handed work under 5 minutes ago: does not count", so listing `archive_conflict` among the 5-minute events has no effect. That also conflicts with R6 ("a red or conflict hand-back ... takes a slot at once"). R3 also lists the 5-minute case without the in-flight qualifier that R5 and the table apply. The spec should decide whether an archive-conflict hand-back, or a fresh archive-conflict session, takes a slot, and make R3, R5, R6, the table and the event list agree.

<!-- fr:journal kind=finding scope=spec id=first-review-5 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-5 · finding [open] (reviewer: in scope) · R5 treats an unread session of a batch no longer in flight as free, against q3-idle-free and the brief

check: decisions
target: spec
evidence: decision q3-idle-free ("unknown or unread keeps it"); brief ("Do not treat unreadable evidence as spare capacity"); spec R5 and the table's "not in flight" rows for unknown/read failed
scope: the spec narrows a recorded operator decision without a decision of its own
q3 says an unknown or unread worker keeps its slot, with no limit to batches in flight. The spec frees an unread session of a cancelled or landed batch with an event under 24 hours, so a cancelled batch whose worker still works on a runner that failed its read counts as spare capacity. Either count these (the 24-hour window already bounds it), or record the narrowing as an operator decision and cite it in R5.

<!-- fr:journal kind=finding scope=spec id=first-review-6 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-6 · finding [open] (reviewer: in scope) · `batch merge` would overwrite drive-limits.json with default limits, its own selection and unread workers

check: codebase
target: spec
evidence: spec "The record and the pages" ("At the end of each full `--yes` pass the driver writes drive-limits.json"), "Planner and executor" ("`batch merge` starts nothing, so it reads no worker"); commands/triage_batch_cmd.py:1851-1856 (WaveDriver with `max_inflight=DEFAULT_MAX_INFLIGHT`, named = the merge's batches, `queue_only`)
scope: the record is new in this change; the spec does not exclude the queue-only driver
`batch merge` runs `--yes` WaveDriver passes. Under the spec as written it writes a record with the default limits, its own batch ids as the named selection, and every batch in flight as `not read` (its `workers` is None). The Batches page, Next up and `drive status` then show the merge's limits and workers instead of the last drive's. The spec should say that a `queue_only` pass writes no record and prints no limit line, and the plan should test it.

<!-- fr:journal kind=finding scope=spec id=first-review-7 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-7 · finding [open] (reviewer: in scope) · Cloud driver: `drive pass` defaults --max-inflight to 3, and its self-re-home carries no limit

check: codebase
target: spec
evidence: spec R1 ("default 4", "a supervised, restarted or printed drive command carries them"), R11; commands/triage_drive_cmd.py:463-466 (default 3), :976-982 (drive status when another host drives); triage/drift.py:335-352 (`driver_brief`: scope args, state repo and generation only)
scope: R1 claims both options exist on `drive pass` and carry through a restart; the cloud restart is the re-home
`fr triage drive pass --max-inflight` defaults to 3, not 4, so R1's default and R11's "use the defaults" are wrong for the cloud driver. The cloud driver restarts by re-homing itself with `drift.driver_brief`, whose command carries neither limit, so a re-homed driver drops `--max-workers` (and, already today, `--max-inflight`). drift.py is not in the plan's files. Also, `drive status` on a host where another host or the cloud drives would show this host's stale record. The spec should state `drive pass`'s defaults, carry both limits through `driver_brief`, say what `drive status` shows when the lease is held elsewhere, and add drift.py to the plan.

<!-- fr:journal kind=finding scope=spec id=first-review-8 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-8 · finding [open] (reviewer: in scope) · R10 is designed for the preflight refusal only; can_dispatch and an already-live item still end the driver

check: codebase
target: spec
evidence: spec R10, Design "Runner refusal"; triage/batch_dispatch.py:943-948 (`can_dispatch` false and `existing_dispatches` both `ports.fail`, exit 2), :945-947 (preflight)
scope: R10's text covers every runner refusal to start a batch; the design converts one of three
`dispatch_batch` also refuses through `ports.fail` when the runner does not take run-unit work, and when the runner already holds the item live. In a driver pass both still end the driver with exit 2. R10 says a runner that refuses to start a batch is reported, uses no slot and does not end the driver. The spec should name each refusal the driver turns into `RunnerDispatchError`, or narrow R10's words to preflight and dispatch.

<!-- fr:journal kind=finding scope=spec id=first-review-9 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-9 · finding [open] (reviewer: in scope) · Batches on a runner this driver does not carry count as `state unknown` workers for their whole flight

check: consistency
target: spec
evidence: spec R3, Design "The reading" ("A runner this driver does not carry ... leaves its sessions unread"); batch_drive.py:279-282 (`Snapshot.refused`: another runner named explicitly, cloud-triage §E); wave_driver_recovery.py (`adapter.carries` checks)
scope: unsure, tagged in: a consequence of this change's worker rule in a mixed host/cloud scope
A host driver cannot read a cloud batch's sessions, so under R3 every such batch in flight counts against `--max-workers` until it lands. Those sessions use no host capacity, and the docs are to relate the worker limit to the host's capacity (R13). With the default `--max-workers` equal to `--max-inflight`, a few cloud batches in review can stop the host from starting anything. The spec should decide explicitly whether another driver's runner counts, and if it does, give the words (for example "runs on <runner>, which this driver does not carry") so the hold line explains it.

<!-- fr:journal kind=finding scope=spec id=first-review-10 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-10 · finding [open] (reviewer: in scope) · "Full pass" is ambiguous: it is also the name of one pacing pass kind

check: consistency
target: spec
evidence: spec R9 ("Each full pass ends with both counts"), "The record and the pages" ("each full `--yes` pass"); triage/probe.py:269-292 (`full` / `partial` / `essential` / `quiet`)
scope: the spec's own wording, and it decides when the record and the wake are current
In the pacing code `full` is one pass kind, and partial and essential passes plan too. Read literally, the record is written and both counts printed only every 15 minutes, so the quiet-pass wake (R12) and the pages lag. Say "each pass that plans (not quiet)", and say whether an essential pass, which keeps the last board, writes the record.

<!-- fr:journal kind=finding scope=spec id=first-review-11 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-11 · finding [open] (reviewer: in scope) · "`Pass` carries both sets" does not say whether the sets include the planned starts

check: consistency
target: spec
evidence: spec "Planner and executor"; batch_drive.py:466-469 (`occupants`: "before them"), :1268, :1389 (`occupants=before`)
scope: the executor rule only works with one of the two readings
Today `Pass.occupants` is the set before the pass's dispatches. If the new sets include the planned starts and the executor also "adds the batches the pass started", the executor counts each planned start before it runs and refuses the last start(s) at the edge of a limit. The spec should state that `Pass` carries the sets as they stood before the planned starts.

<!-- fr:journal kind=finding scope=spec id=first-review-12 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-12 · finding [open] (reviewer: in scope) · The Design shape leaves out files the Design changes

check: consistency
target: spec
evidence: spec "Design shape" vs "Design"; triage/pacing.py:142-158 (Pacer.plan `always`); commands/triage_kanban_cmd.py:670 (write_board); commands/triage_cmd.py:1419 (write_backlog); triage/render.py:1038 (next_up); triage/wave_driver.py:68 (max_inflight); triage/wave_driver_snapshot.py:373 (Snapshot); triage/wave_driver_queue.py:705 (_dispatch_failed words); commands/triage_drive_loop.py:560 (_supervise_drive); commands/triage_drive_loose.py:125 (act_loose)
scope: the picture should show what the text describes
The Design changes the Pacer's `always` set, the board and backlog writers, the snapshot builder, the WaveDriver constructor, `_dispatch_failed`'s words, the supervised command and `act_loose`. None of these files is in the shape. Add them, or group them under the globs the plan uses.

<!-- fr:journal kind=finding scope=spec id=first-review-13 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### first-review-13 · finding [open] (reviewer: in scope) · plan: files leave out the change fragment and the cloud runner's in-flight-cap comment

check: plan
target: plan
evidence: plan 01.yaml phase.files, P1.T4.S2 ("Add the minor change fragment"), P1.T4.S3 ("remove every remaining in-flight cap wording"); AGENTS.md:1159-1170 (`.changes/<branch-slug>.yaml`, or under quiet the feature's `change.yaml` on `fr`); packages/fr-claude-cloud/src/fr_claude_cloud/runner.py:74
scope: the phase's own steps touch files outside its file list
No files entry covers the fragment, or the fr-claude-cloud comment "The wave driver's in-flight cap decides" that T4.S3 must reword. drift.py is also missing if s7 is fixed. `tests/scenarios/fixtures/*` may not match a nested fixture directory such as `fixtures/drive-limits/bin/hc`; I am not sure how fr's glob treats `/`. Add the paths.

<!-- fr:journal kind=discovery scope=spec id=first-review-14 created=2026-12-30T13:01:54+00:00 -->
### first-review-14 · discovery · First review, out of scope: Next up's dependency check ignores the landed batch's lifecycle, unlike drive_pass

check: codebase
target: spec
evidence: triage/views.py:885-887 (`meets_dependency(stage, labels=...)`, no `lifecycle`) vs triage/batch_drive.py:1306-1313 (`lifecycle=snap.dep_lifecycle.get(d, "")`)
scope: pre-existing, in the prerequisite steps super-fr#2351 owns
Next up decides "waits for X to merge" without the typed obligations the driver reads, so it can show a batch as free while the driver waits on its prerequisite's lifecycle. This change prints the plan's own reason in Next up (P1.T3.S3), which may hide this. The remaining divergence belongs to #2351.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-30T13:01:54+00:00 -->
### spec-plan-review-1 · review · independent spec review: 14 findings

Examined: spec (Background, R1-R13, Design, Design shape, Verification, Test Plan), the spec journal (brief, q1-q7, light-path), the plan (_prose, 01.yaml, _meta) and acceptance.yaml, against the code at the branch.
verified:
- packages/fr/src/fr/triage/batch_drive.py:124 — DEFAULT_MAX_INFLIGHT = 4
- packages/fr/src/fr/triage/batch_drive.py:130 — IN_FLIGHT = {dispatched, pr-open}
- packages/fr/src/fr/triage/batch_drive.py:1014-1024 — cap_occupants: every batch in flight bar the waiting list, no session, no selection
- packages/fr/src/fr/triage/batch_drive.py:1262-1335 — step 4: awaiting, rejected, dead and unmet deps, snap.refused, then the cap, then dispatch_held; refused repos join `waiting`
- packages/fr/src/fr/triage/batch_drive.py:1319-1325 — "the in-flight cap (N) is full" line
- packages/fr/src/fr/triage/batch_drive.py:466-475,1389 — Pass.occupants (before starts), Pass.in_flight
- packages/fr/src/fr/triage/wave_driver_execute.py:185-418 — _run_pass: read order, queue executor before actions, queue_only filter, _drift and _restart_sessions after actions
- packages/fr/src/fr/triage/wave_driver_execute.py:710-829 — _act counts in_flight from plan occupants; RunnerDispatchError -> _dispatch_failed
- packages/fr/src/fr/triage/wave_driver_queue.py:705-718 — _dispatch_failed sets failed_write (--once exits 1)
- packages/fr/src/fr/triage/batch_dispatch.py:486-489,943-948,962-968 — RunnerDispatchError; preflight/can_dispatch/existing refusals are ports.fail
- packages/fr/src/fr/triage/wave_driver_recovery.py:148,273,307,413-449 — conflict, red_handback, fresh conflict events and their delivered values; hand-backs only to idle sessions
- packages/fr/src/fr/triage/wave_driver_archive.py:103-136 — archive_conflict hand-back to the close-out
- packages/fr/src/fr/triage/wave_driver_queue.py:338-397 — handback_owed, queue hand-back through _conflict/_recover; operator_entries.py:191 carry_hand_back
- packages/fr/src/fr/triage/model.py:1296,1307,1335,1348,1394-1406,1469-1478,1587 — dispatch, cancel, ConflictDelivery, conflict, replacement (result success), red_handback (delivered session), archive_conflict
- packages/fr/src/fr/triage/session_watch.py:115-157 — session_items (batch, close-out, fresh conflict sessions)
- packages/fr/src/fr/commands/triage_kanban_cmd.py:292-305 — _observe (SessionObserver, else session_statuses)
- packages/fr-dispatch/src/fr_dispatch/protocols.py:151 — SessionStatus vocabulary matches the table
- packages/fr-claude-cloud/src/fr_claude_cloud/mailbox.py:311-319 — a pending cloud dispatch reads `unknown`
- packages/fr/src/fr/triage/probe.py:37,269-292,338 — FULL_EVERY 15 min, pass_kind quiet, plan_pass `always`
- packages/fr/src/fr/triage/pacing.py:112-163 — Pacer.plan builds `always`
- packages/fr/src/fr/triage/kanban.py:149,503-528 — "held by the in-flight cap" phrase; _default_plan at the default cap
- packages/fr/src/fr/triage/views.py:191-280,838-896 — drive_snapshot(max_inflight), next_up's cap reason
- packages/fr/src/fr/commands/triage_kanban_cmd.py:670 — write_board; packages/fr/src/fr/commands/triage_cmd.py:1419 — write_backlog
- packages/fr/src/fr/commands/triage_drive_cmd.py:953-982 — drive status
- packages/fr/src/fr/commands/triage_batch_cmd.py:1900-1931,2282-2333,2357-2466 — loop_command, build_driver, batch drive (--supervise, --once printed command)
- packages/fr/src/fr/commands/triage_drive_loop.py:560-597 — _supervise_drive goes through loop_command
- packages/fr/src/fr/commands/triage_drive_loose.py:125 — act_loose passes in_flight
- packages/fr/src/fr/triage/state_ref.py:55 — REF_FILES
- docs/explainers/fr-wave-driver.md:771 — "Why is there a cap?"; docs/host-capacity.md:23 — nothing reserves yet
- plugins/super-fr/skills/fr-triage/SKILL.md, .opencode/skills/fr-triage/SKILL.md, .hermes/skills/fr/fr-triage/SKILL.md, tests/integration/test_scenarios.py, tests/unit/test_triage_driver_cap.py, AGENTS.md — exist
- spec `## Test Plan` heading exact; no post-merge command outside it; acceptance rows cover R1-R13; the plan has one agentic phase, red/green/refactor per task, all four rows linked

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · Starting a limit-held batch after a failed start leaves the summary, the action line, the publish, the claim check and the record wrong

check: consistency
target: spec
evidence: spec Design "Planner and executor" (the third paragraph: "A start that fails adds nothing ... Only such a failure can leave room ... The pass's summary counts it as started"); wave_driver_queue.py:166 (`settle(plan.summary, held=len(self._unstarted))`), :705-718 (`_dispatch_failed` never adds to `_unstarted`); wave_driver_execute.py:391-392 (`publish_pass(..., after_dispatch=True)` only when `action.kind == "dispatch"`), :400-404 (the line printed from the action's own kind), :407 (`doing` = `plan.in_flight - self._unstarted`), :728-729 (a `held` action returns before) :737-741 (the `_held_now` claim check); batch_preflight.py:250-256 (`_claim_for_dispatch`: a member held elsewhere fails with exit 2)
scope: the fix for s2 adds this rule, and the rule covers only half of what it changes
The spec says only that the summary counts batch B, which a limit held and which started in the slot that the failed start A left. Today A is never marked unstarted, so `summary.in_flight` and `doing` still count A as dispatched. With B counted too, the pass reports one batch too many in flight and one too few pending, and the quiet passes that follow repeat that summary. Kept as `held`, B is printed as held and never published after its dispatch. The re-ask also comes before the `_held_now` check, so a B whose claim was lost goes to `dispatch_batch`, which ends the driver with exit 2. A start held by a lost claim (`_held_now`) also leaves room, so "only such a failure" is wrong. The spec should say that B goes through the same steps as a planned dispatch (`_held_now`, the dispatch line, the publish, `_unstarted`), that a failed or claim-held start counts as pending, and that the record lists what the executor left held, not what the plan held.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · A re-home is counted only through rehomes.yaml, which the executor and `active_workers` never read (the fix for s3)

check: codebase
target: spec
evidence: spec Design "What counts" (`active_workers(batches, stages, items, seen, now)`; the 5-minute case "for a re-home, the drift ledger"), "Planner and executor" (the executor adds the 5-minute case "from the judgements it has just loaded"; "`_drift` moves before the actions, so the sessions it re-homes are counted before any start"); wave_driver_execute.py:301 (the plan is made before `_drift` runs), :400-402; wave_driver_recovery.py:555 (`_drift` returns None), :655-670 (`ledger.with_rehomes(asked, at=...)`, then `save_ledger`, whose OSError is only reported); drift.py:192-197 (an entry holds `item` and `at`), :45 (`rehomes.yaml`)
scope: this is the fix for s3. Moving `_drift` does not make the count happen
The plan is made before `_drift`, so its sets show the re-homed session as idle. The executor adds only this pass's starts and the 5-minute events in judgements.yaml. A re-home writes nothing there, and `active_workers` has no parameter for the ledger. So the starts that follow a re-home in the same pass are not held by it, which is what s3 was about. When `save_ledger` fails, the next pass, or a driver restarted at once, has no evidence either. The spec should: have `_drift` return the batches it re-homed so the executor adds them; give `active_workers` the ledger's re-home times (and the plan the same in T1.S1, where "each event kind" leaves the ledger out); and say what a failed ledger write leaves (for example, the batch is kept in memory for 5 minutes). Running `_drift` before the plan is the other way to do it.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · The quiet-pass wake fires on any free slot, so a batch the outstanding limit held turns every quiet pass into a collect

check: consistency
target: spec
evidence: spec R12 ("after a worker slot frees"), Design "Quiet passes" ("When a slot is free now ... the repos of the held batches join ... `always` in `Pacer.plan`"); pacing.py:142-158 (`always`, then `plan_pass`); wave_driver_execute.py:196-197 (a pass that collects is not quiet)
scope: the wake is new in this change
On a quiet pass nothing changed on the forge, so the outstanding count is the recorded one. The only slot that can free is a worker slot. Take a batch the outstanding limit held while the worker limit had room. Read literally, "a slot is free now" is true on every quiet pass. The held repos join `always`, the pass collects and plans, the batch is still held, and the next pass does the same, for as long as the outstanding limit is full (CI, the queue, an approval). Pacing never gets a quiet pass in that time. The wake should fire only when every limit that held the batch in the record has room now: the outstanding count from the record, the worker count from this read. T3.S1 should test that a batch held by the outstanding limit leaves the pass quiet while the worker limit has room.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · The 24-hour window starts at the last batch event, which a landing never writes, and it frees workers read as working or blocked

check: decisions
target: spec
evidence: spec R5, Design "What counts" ("A batch is looked at while it is in flight, or while its last event is under 24 hours old"; "With no reading at all ... every batch in flight counts as `not read`"); decision q2-blocked-holds; brief ("Keep genuine active work counted"); model.py:1296-1600 (the batch event kinds: no landing event; `queue_land` at :1713 is a queue event); batch_drive.py:1106-1145 (landing is read from facts, `snap.merged_at`)
scope: the rule is this change's. Unsure whether the operator meant to free positive evidence after 24 hours, so tagged in
A PR merged by hand or by the queue writes no batch event. For a batch whose last event (its dispatch or an update) is more than 24 hours old, the window has already passed when it lands, so from the next read its session is not looked at even while the runner says it works. After 24 hours the window also frees a session that the read says is working or blocked: a cancelled batch whose worker carries on, or one waiting on a question. That contradicts q2-blocked-holds and the brief, and the 24 hours was meant to bound unknown evidence (s5). The offline-view rule also counts only batches in flight, against R5's "same rules". The spec should start the window at the landing (`merged_at`) or the cancel. It should keep counting a session read as working or blocked whatever its age, or record that narrowing as an operator decision. It should also make the offline-view rule match R5.

<!-- fr:journal kind=finding scope=spec id=s19 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### s19 · finding [open] (reviewer: in scope) · With R5, a batch on a runner this driver does not carry holds a worker slot for 24 hours after it lands (the fix for s9)

check: consistency
target: spec
evidence: spec R3 ("also because this driver does not carry its runner"), R5, the table row "on a runner this driver does not carry | yes"; R1 (`--max-workers` defaults to `--max-inflight`, 4); wave_driver_reads.py:744-746 (`adapter.carries` decides what a host driver reads)
scope: the fix for s9 decided this for batches in flight; R5 carries it to landed and cancelled batches, where no read can ever change it
A host driver can never read a cloud batch's session. Under R5 every cloud batch that landed or was cancelled in the last day counts as "runs on <runner>, which this driver does not read". At the default worker limit, four such batches stop the host from starting anything for a day, though they use none of the host's capacity and their own driver counts them. This is not a reading that failed (the brief's case), because no read is possible. The spec should say that a batch not in flight on a runner this driver does not carry does not count, or record that it counts as an operator decision. T1.S1 should pin whichever it chooses.

<!-- fr:journal kind=finding scope=spec id=s20 created=2026-12-30T13:01:54+00:00 state=open review_scope=in -->
### s20 · finding [open] (reviewer: in scope) · plan: no test for the can_dispatch refusal that R10 now covers

check: plan
target: plan
evidence: spec Design "Runner refusal" ("a `preflight` refusal and a `can_dispatch` refusal ... raise `RunnerDispatchError`"); plan 01.yaml P1.T2.S1 ("a runner that refuses in preflight or fails to dispatch holds no slot ..."), P1.T2.S2; batch_dispatch.py:943-944
scope: the fix for s8 put can_dispatch into the design, and the Red step does not test it
T2.S2 changes both refusals, but T2.S1 tests only preflight and a failed dispatch. If the `can_dispatch` path keeps `ports.fail`, the driver still ends with exit 2 and no test catches it. Add a runner that does not take run-unit work: no slot, the loop goes on, `--once` exits 1, `batch dispatch` keeps exit 2.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-2 created=2026-12-30T13:01:54+00:00 -->
### spec-plan-review-2 · review · independent spec-plan review: 6 findings

Earlier findings:
- s1 fixed: R2 "A selected batch whose repo this pass could not read still counts"; Design `Snapshot.drive` "before the batches of unread repos are left out"; T1.S1 and T2.S1 test it.
- s2 fixed in intent: R10 "The slot goes to the next batch in the same pass"; Design "the executor asks `hold` again there". The accounting is incomplete: s15.
- s3 not fully fixed: R3 and R6 name re-homes, and the 5-minute case reads the drift ledger, but neither the executor nor `active_workers` reads it: s16.
- s4 fixed: R6 "A red, conflict or archive-conflict hand-back and a re-home"; the table no longer has an in-flight column; R5 "counts by the same rules".
- s5 fixed: R5 "counts by the same rules for 24 hours" (unknown keeps its slot). The window has its own problems: s18.
- s6 fixed: "`batch merge` writes none" and "`batch merge` starts nothing, so it reads no worker"; T3.S1 and T2.S1 test it. Its selection is pr-open batches only, so it prints no limit line.
- s7 fixed: R1 "3 on the cloud's `drive pass`", "re-homed"; Design "The cloud driver" (`drift.driver_brief` names both limits); R11 "While another host drives"; drift.py is in the plan's files.
- s8 fixed: Design "Runner refusal" (preflight and can_dispatch raise `RunnerDispatchError`; a live session with no recorded dispatch still ends the driver); R10 narrowed to match. The plan has no test for can_dispatch: s20.
- s9 fixed (decided): the table row "on a runner this driver does not carry | yes, `runs on <runner>...`", and R3. Combined with R5 it overreaches: s19.
- s10 fixed: "each `--yes` pass that is not quiet, an essential one included"; R9 "Each pass that is not quiet".
- s11 fixed: "`Pass` carries both sets as they were before the planned starts."
- s12 fixed: the Design shape now lists pacing, views/kanban/render, the snapshot, wave_driver, the queue, drift, batch_dispatch, drive_loop, drive_loose, kanban_cmd and triage_cmd.
- s13 fixed: `.changes/*.yaml`, fr-claude-cloud runner.py and drift.py are in the files. AGENTS.md:1167 accepts `.changes/` under quiet.
Examined: the corrected spec, the plan (_prose, 01.yaml, _meta) and acceptance.yaml against the branch: `_run_pass` order, `_act`, `_settled`, `settle`, `_dispatch_failed`, `_drift` and its ledger, `driver_brief` and its one caller, `plan_paced_pass` and `Pacer.plan`, `_chosen` and the snapshot's left-out repos, the claim checks in front of a dispatch, the existing session reads, and the batch event kinds.
verified:
- packages/fr/src/fr/triage/wave_driver_snapshot.py:81-87 — `_chosen`: named, else `default_selection`
- packages/fr/src/fr/triage/wave_driver_snapshot.py:142-148 — `_left_out`, then `chosen` without the unread repos, so `Snapshot.drive` has to be taken before :146
- packages/fr/src/fr/triage/wave_driver_execute.py:301,327-331 — the plan is made, then the single-pass check on planned dispatches. A substituted start follows a planned dispatch, so `--single-pass` stays correct
- packages/fr/src/fr/triage/wave_driver_execute.py:399-402 — `_record_released`, then `_drift`, after the action loop
- packages/fr/src/fr/triage/wave_driver_execute.py:404-411 — `_settled`, `doing` from `plan.in_flight - _unstarted`, `_record_pass`, `_write_owed` skipped on an essential pass
- packages/fr/src/fr/triage/wave_driver_execute.py:436-449 — `_quiet_pass` reuses the recorded summary
- packages/fr/src/fr/triage/batch_drive.py:1261-1335 — step 4: cap before `dispatch_held`, so an essential or quota-held pass plans no start and a limit-held batch is never started past a quota hold
- packages/fr/src/fr/triage/batch_drive.py:439-450 — `settle(held=...)` moves unstarted dispatches to pending
- packages/fr/src/fr/triage/batch_dispatch.py:943-948,961-968 — can_dispatch and preflight come before the claims and the launch, so a `RunnerDispatchError` from them leaves nothing written
- packages/fr/src/fr/triage/batch_dispatch.py:612,673-732 — `dispatch --repair` records a missing dispatch event at the current time (an adoption writes a `dispatch` event, as the 5-minute case says)
- packages/fr/src/fr/triage/drift.py:334-352 — `driver_brief` takes no limits today; its only caller is triage_drive_cmd.py:335
- packages/fr/src/fr/commands/triage_drive_cmd.py:463-466 — `drive pass --max-inflight` defaults to 3
- packages/fr/src/fr/commands/triage_cmd.py:914-943 — `plan_paced_pass` is the path into `Pacer.plan`, inside the plan's `triage_*.py` glob
- packages/fr/src/fr/commands/triage_batch_cmd.py:1851-1856 — `batch merge` names only its pr-open batches, so it plans no dispatch-step `held`
- packages/fr/src/fr/triage/wave_driver_recovery.py:233,454 — the hand-backs read their session's status fresh, so moving `_drift` first does not deliver two briefs to one session
- packages/fr/src/fr/triage/model.py:1348,1473,1587,1394 — `conflict` and `archive_conflict` (`delivered` session, fresh or held), `red_handback` (session or none), `replacement` (result success): the 5-minute case's fields exist
- packages/fr/src/fr/triage/claims.py:303-318 — claims are owed for waved batches before dispatch, so a limit-held batch has its claim actions planned
- AGENTS.md:1159-1170 — `.changes/<branch-slug>.yaml` is valid under quiet

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-30T13:01:54+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · Over-admission cases (unread repo, refused start, re-home, restart, quiet wake) need deterministic driver tests, not only the scenario

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-30T13:01:54+00:00 lens=errors step=spec-plan-review -->
### lens-errors-1 · lens · A failed read, a failed record or ledger write and a runner refusal each decide whether a slot is free

<!-- fr:journal kind=finding scope=spec id=first-review-1-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-1 -->
### first-review-1-resolved · finding [fixed] · resolves first-review-1: R2's selection drops selected in-flight batches of an unread repo, so the outstanding limit over-admits

R2 and the new Snapshot.drive: a selected batch of an unread repo still counts.

<!-- fr:journal kind=finding scope=spec id=first-review-2-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-2 -->
### first-review-2-resolved · finding [fixed] · resolves first-review-2: A planned start the runner refuses keeps its slot for that pass and holds the batches behind it

R10 and Design 'Planner and executor': the slot goes to the next batch in the same pass.

<!-- fr:journal kind=finding scope=spec id=first-review-3-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-3 -->
### first-review-3-resolved · finding [fixed] · resolves first-review-3: The drift re-home starts work in idle sessions after the pass dispatched, and nothing counts it

R3, R6: a re-home takes a slot; _drift runs before the actions and returns what it re-homed.

<!-- fr:journal kind=finding scope=spec id=first-review-4-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-4 -->
### first-review-4-resolved · finding [fixed] · resolves first-review-4: archive_conflict is in the 5-minute event list, but it only happens on landed batches, which the table says never count in that case

R3, R5, R6, the table and the event list now apply one rule to batches in flight and not.

<!-- fr:journal kind=finding scope=spec id=first-review-5-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-5 -->
### first-review-5-resolved · finding [fixed] · resolves first-review-5: R5 treats an unread session of a batch no longer in flight as free, against q3-idle-free and the brief

R5: an unread session of a batch no longer in flight counts for 24 hours.

<!-- fr:journal kind=finding scope=spec id=first-review-6-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-6 -->
### first-review-6-resolved · finding [fixed] · resolves first-review-6: `batch merge` would overwrite drive-limits.json with default limits, its own selection and unread workers

'The record and the pages': batch merge writes no record.

<!-- fr:journal kind=finding scope=spec id=first-review-7-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-7 -->
### first-review-7-resolved · finding [fixed] · resolves first-review-7: Cloud driver: `drive pass` defaults --max-inflight to 3, and its self-re-home carries no limit

R1, R11 and 'The cloud driver': the default of 3 is stated, driver_brief carries both limits, drive status names the other host.

<!-- fr:journal kind=finding scope=spec id=first-review-8-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-8 -->
### first-review-8-resolved · finding [fixed] · resolves first-review-8: R10 is designed for the preflight refusal only; can_dispatch and an already-live item still end the driver

R10 and 'Runner refusal': preflight and can_dispatch no longer end the driver; the one case that still does is stated with its reason.

<!-- fr:journal kind=finding scope=spec id=first-review-9-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-9 -->
### first-review-9-resolved · finding [fixed] · resolves first-review-9: Batches on a runner this driver does not carry count as `state unknown` workers for their whole flight

The table gives it its own words; R5 limits it to batches in flight.

<!-- fr:journal kind=finding scope=spec id=first-review-10-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-10 -->
### first-review-10-resolved · finding [fixed] · resolves first-review-10: "Full pass" is ambiguous: it is also the name of one pacing pass kind

'Each pass that is not quiet', an essential one included.

<!-- fr:journal kind=finding scope=spec id=first-review-11-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-11 -->
### first-review-11-resolved · finding [fixed] · resolves first-review-11: "`Pass` carries both sets" does not say whether the sets include the planned starts

Pass carries both sets as they were before the planned starts.

<!-- fr:journal kind=finding scope=spec id=first-review-12-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-12 -->
### first-review-12-resolved · finding [fixed] · resolves first-review-12: The Design shape leaves out files the Design changes

The Design shape lists every file the Design changes.

<!-- fr:journal kind=finding scope=spec id=first-review-13-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=first-review-13 -->
### first-review-13-resolved · finding [fixed] · resolves first-review-13: plan: files leave out the change fragment and the cloud runner's in-flight-cap comment

The plan's files name drift.py, the fr-claude-cloud runner and .changes; reviewed again in the second attempt.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: Starting a limit-held batch after a failed start leaves the summary, the action line, the publish, the claim check and the record wrong

Design 'Planner and executor': a substituted start takes every step of a planned one, a start that did not happen goes into _unstarted, the record lists what the executor left held.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: A re-home is counted only through rehomes.yaml, which the executor and `active_workers` never read (the fix for s3)

_drift returns the re-homed batches and the executor adds them; the reading takes the ledger's times; a failed ledger write is remembered in memory.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: The quiet-pass wake fires on any free slot, so a batch the outstanding limit held turns every quiet pass into a collect

'Quiet passes': the wake needs room under both limits, the outstanding count from the record.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: The 24-hour window starts at the last batch event, which a landing never writes, and it frees workers read as working or blocked

R5: 24 hours from the landing, the cancel or the last event, then as long as the worker is read as working or blocked; the offline view is stated.

<!-- fr:journal kind=finding scope=spec id=s19-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=s19 -->
### s19-resolved · finding [fixed] · resolves s19: With R5, a batch on a runner this driver does not carry holds a worker slot for 24 hours after it lands (the fix for s9)

R5 and the table: outside flight such a batch does not count.

<!-- fr:journal kind=finding scope=spec id=s20-resolved created=2026-12-30T13:01:54+00:00 state=fixed resolves=s20 -->
### s20-resolved · finding [fixed] · resolves s20: plan: no test for the can_dispatch refusal that R10 now covers

The case is owed in the spec's 'Tests beside the plan's', which the phase implements; the plan text is unchanged.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-30T13:02:52+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  drive-limits-docs: none
  drive-limits-explained: none
  drive-limits-no-overrun: none
  drive-limits-two: none
row_kinds:
  drive-limits-docs: none
  drive-limits-explained: candidate
  drive-limits-no-overrun: candidate
  drive-limits-two: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-30T19:58:53+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenario covers every row before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)

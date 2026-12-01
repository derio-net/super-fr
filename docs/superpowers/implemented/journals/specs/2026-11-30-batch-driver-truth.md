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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · An owed hand-back whose eject decision is skip can never be discharged

R9 discharged only on a later event; a skip writes none, so R10 would plan it forever. Also a probe's conflict event could discharge an owed red one.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Owed hand-backs no branch discharges are retried silently forever

carries-elsewhere, a lasting blocked/unknown status and a failing status read write no event; nothing surfaces them.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The schema bump omits the skill, docs and AGENTS.md surfaces that pin 14

test_fr_triage_skill_schema pins the fr-triage skill's schema to JUDGEMENTS_SCHEMA; two docs pages and AGENTS.md state 14.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The Test Plan step has no [tester] tag and its rows pointer is at the end

spec.py reads the tag and (rows: …) only at the item's start.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R5's non-red warns are printed every pass for the same head

a plain warn is planned and printed every pass; existing once-said warns key on snap.warned.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The Design shape omits batch_drive_types.py for the new action kind

ActionKind is a closed Literal; whether the action is pending work was unstated.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · owe after queue_eject loses the retry on a crash between them

R8 must record the owed event before queue_eject.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-30T09:19:28+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · batch_drive.py has ~60 lines of budget left

R5's branch and R10's planning would land in a budget-held module.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-30T09:19:28+00:00 state=open review_scope=out -->
### s9 · finding [open] (reviewer: out of scope) · Version-drift re-home reads done as mid-turn

drift.py re-homes only idle sessions; a done session is never re-homed. A restart, not a message: adjacent to R3.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-30T09:19:28+00:00 -->
### spec-review-1 · review · independent spec review: 9 findings (8 in, 1 out)

fr-spec-reviewer checked the spec against the five operator decisions, the codebase (file:line for every named symbol) and itself. s1-s8 in scope and fixed in the spec; s9 out of scope.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: An owed hand-back whose eject decision is skip can never be discharged

R8 records no owed hand-back on a skip decision; R9 discharges only on the event kind matching the reason.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Owed hand-backs no branch discharges are retried silently forever

New R10a: an owed hand-back undischarged after 30 minutes is a handback-owed Need on the board and in the driver's Needs.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The schema bump omits the skill, docs and AGENTS.md surfaces that pin 14

R11 and the Design now name the fr-triage skill and its two mirrors, docs/explainers/fr-triage.md, docs/herdr-control-sessions.md and AGENTS.md; Literal[15] and the stamp comment.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The Test Plan step has no [tester] tag and its rows pointer is at the end

Test Plan item now starts `[tester] (rows: herdr-handback-live)`.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R5's non-red warns are printed every pass for the same head

R5 warns carry a red-wait key and are said once per batch, head and cursor state via snap.warned.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The Design shape omits batch_drive_types.py for the new action kind

Shape adds batch_drive_types.py (ActionKind + eject-handback) and views.py; the planned action counts as pending work (R10).

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: owe after queue_eject loses the retry on a crash between them

R8 and the Design: owe is recorded first, before queue_eject; a re-eject owes again and R9 absorbs it.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-30T09:19:28+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: batch_drive.py has ~60 lines of budget left

R5's branch and R10's planning move to the new pure module handback_plan.py; batch_drive.py keeps cap_occupants and two calls.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-30T09:19:28+00:00 state=open resolves=s9 out_of_scope=true -->
### s9-resolved · finding [out-of-scope] · resolves s9: Version-drift re-home reads done as mid-turn

Drift re-homing is a restart policy, not a hand-back; this change does not touch drift.py and did not cause it. To be filed at deliver.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T09:19:31+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  driver-cap-one-rule: none
  driver-done-takes-handback: none
  driver-eject-handback-owed: none
  driver-red-after-deliver: none
  herdr-handback-by-pane: none
  herdr-handback-live: tester
row_kinds:
  driver-cap-one-rule: none
  driver-done-takes-handback: none
  driver-eject-handback-owed: none
  driver-red-after-deliver: none
  herdr-handback-by-pane: none
  herdr-handback-live: live
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-batch-driver-truth-p2 created=2026-11-30T09:22:30+00:00 -->
### phase-split-2026-11-30-batch-driver-truth-p2 · decision · ask: phase 2 serves its own member issue (#1823)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-batch-driver-truth-p3 created=2026-11-30T09:22:34+00:00 -->
### phase-split-2026-11-30-batch-driver-truth-p3 · decision · ask: phase 3 serves its own member issue (#1822)

<!-- fr:journal kind=finding scope=spec id=s9-resolved-2 created=2026-11-30T10:55:37+00:00 state=open resolves=s9 tracked_by=https://github.com/derio-net/super-fr/issues/1827 -->
### s9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1827] · resolves s9: Version-drift re-home reads done as mid-turn

Filed at deliver as https://github.com/derio-net/super-fr/issues/1827.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-01T14:54:58+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: post-merge — operator-driven: on the live wave driver with herdr, restart an idle batch session with `fr-herdr restart-idle --yes`, then check `herdr agent list` shows the agent under its `b-…` name. Make that batch's PR red after `deliver` (or wait for a queue eject) and see the driver line "handed back to its session" and the prompt arrive in the pane, including when the agent's name was cleared by hand first (`herdr agent rename <pane> --clear`). Record the walk on `herdr-handback-live`.

Evidence: live driver 2026-12-01 on fr 9.1.0rc12: (1) restart: after the rc.12 install, fr-herdr restart-idle --yes restarted the idle batch sessions and herdr agent list showed each under its b-… name; (2) red after deliver with the name cleared: batch gate-blockers-shared (#1856) delivered and green at 9182f188b, w45:p4 cleared with herdr agent rename --clear, a staged failing test pushed as 32194cfb2 at 13:58:20Z; at 14:11:02Z the driver logged "PR #1856 CI failing at 32194cfb2215: ci-ok; handed back to its session", recorded red_handback delivered=session, and the nameless pane went working at 14:11:18Z on the red-CI brief (removed the staged test, no force-push). Corrected: the walk first recorded only part (1).

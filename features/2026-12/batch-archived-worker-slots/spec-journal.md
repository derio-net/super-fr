<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-archived-worker-slots

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-31T09:35:10+00:00 input=true -->
### operator-brief · discovery · Batch archived-worker-slots: stop repeated closeouts from reserving worker slots and clarify Batches warnings (super-fr#2383)

Batch title: Stop repeated closeouts from reserving worker slots and clarify Batches warnings.

super-fr#2383: Wave driver repeatedly adopts old closeouts, indefinitely charging archived
batches against --max-workers. Wave 40 had four working sessions but six workers charged. Each
pass re-adopts archived consumer-delivery and opencode-child-guard, keeping the unreadable
legacy runner inside the 24-hour window.
Note: Fix repeated adoption and counting of historical duplicates together. Distinguish
actionable session failures from routine limits and archived-runner diagnostics in Batches. The
temporary eight-worker limit is not the fix.

Why these belong together: One wave 40 fix for #2383, including the operator comment on
Batches. Make legacy archive adoption idempotent and existing duplicate histories harmless to
capacity; preserve genuine unknown, working, blocked and newly dispatched sessions. Separate
routine limits from actionable warnings; identify affected batches, impact and next action,
deduplicate details. Verify with disposable mixed-runner fixtures across passes and restart,
and visually inspect Batches. Coordinate UI overlap with #2311, do not redesign the board. No
live triage writes, host changes, manual history editing or driver restarts. Leave the PR
draft; do not approve or merge.

Operator comment on the issue: the amber header combines an old herdr preflight refusal
suggesting reconfiguration, a generic fallback notice, and routine driver limits with the same
socket error printed for each old batch. Distinguish routine capacity counts from warnings,
identify the affected batches and whether the current wave is affected, and say whether to act
or no action is needed. Keep repeated underlying errors available once in expandable details.
Do not prescribe switching runners for healthy active workers. Preserve warnings when a
genuinely live session cannot be read.

<!-- fr:journal kind=discovery scope=spec id=root-cause created=2026-12-31T09:35:10+00:00 -->
### root-cause · discovery · closeout_of drops an archived event whose collected PR was closed unmerged, so every pass adopts it again

Read from the scope's state ref (read only): consumer-delivery has 2976 closeout events and
opencode-child-guard 2022, each naming a chore/closeout-* branch whose marker is closed and not
merged. The adoption copies `archive`, so closeout_of answers None for its own record.
claims_released events repeat too (1005 and 444), the last on 2026-12-08.

<!-- fr:journal kind=decision scope=spec id=old-records created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### old-records · decision · Old duplicate records: leave them and ignore them

Operator's answer to question 1 of 4. The driver does not rewrite recorded history; the state file keeps its size.

<!-- fr:journal kind=decision scope=spec id=finished-runner-line created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### finished-runner-line · decision · A runner that only finished batches used and fr cannot read: one neutral line with folded details

Operator's answer to question 2 of 4.

<!-- fr:journal kind=decision scope=spec id=both-pages created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### both-pages · decision · Overview gets the same notes as Batches

Operator's answer to question 3 of 4. The shared page header changes in one place; super-fr#2311 edits the same file.

<!-- fr:journal kind=decision scope=spec id=verification-candidate created=2026-12-31T09:35:10+00:00 decided_by=operator -->
### verification-candidate · decision · Verified by the candidate strategy, with screenshots of Batches; no post-merge gate

Operator's answer to question 4 of 4.

<!-- fr:journal kind=discovery scope=spec id=first-review-findings created=2026-12-31T10:03:55+00:00 -->
### first-review-findings · discovery · What the first spec and plan reviewer raised (SpecPlanReview, attempt abandoned since its fixes changed the plan), and how each was settled

Its ids s1 to s11 are of the abandoned attempt; the second reviewer checked s1 to s10 again.
- s1, R8's cost was false for a batch looked at only through the previous reading: R8 gives the cost by case.
- s2, a quiet close-out's only record is an archived one: R3 and R5 speak of a close-out that a runner started.
- s3, R9 called every batch no longer looked at finished: worded by the rule (with s15).
- s4, Overview skipped runners through notes_only: it goes.
- s5, _landings was private to the driver and _probes dropped batch ids: both moves are in the Design.
- s6, two unknown causes are no session read: warnings of their own.
- s7, an unusable limits record: R7 says it is a warning.
- s8, the design shape left out the renderers: added.
- s9, plan, the scenario's "no read of herdr" and the old loop: the assertions changed (with s16).
- s10, plan, no refactor steps in tasks 1 and 3: added.
- s11, tagged out: a batch dispatched again after its archive keeps the old archived close-out event,
  so a second landing is never owed a close-out. True before this change for every archived event.
  R1 now speaks of the landing that was archived and does not require the gap. Not filed: the
  operator is told of it at delivery.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-31T10:03:55+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · An archived batch kept in the record's watched is still looked at and gives a warning on every pass while its runner is unreadable

target: spec.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-31T10:03:55+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The warning's details quote herdr's own refusal, which tells the reader to switch runner, against R8

target: spec.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-31T10:03:55+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · Note has no stable identity, so its details cannot stay open over a reload when its text changes

target: spec.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-31T10:03:55+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · R9's landed or were cancelled misdescribes abandoned and left-scope batches past 24 hours

target: spec.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-31T10:03:55+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · Scenario world: no merged PRs for the archived batches in the stub forge, no herdr stub, and the walk order is not set

target: plan.

<!-- fr:journal kind=review scope=spec id=spec-plan-review created=2026-12-31T10:03:55+00:00 -->
### spec-plan-review · review · Independent spec and plan review: findings s12 to s16, after a first reviewer whose findings are settled

The first reviewer raised s1 to s11 on the first version. Its corrections changed the plan, so a
second, fresh reviewer read the corrected spec and plan in full: it found s1, s2, s4 to s8 and
s10 settled, s3 and s9 settled in part, and raised s12 to s16. Those five are corrected in the
spec; the plan is as the second reviewer read it.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-31T10:03:55+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: An archived batch kept in the record's watched is still looked at and gives a warning on every pass while its runner is unreadable

R9 and the Design put an archived batch past its 24 hours under the information line; the watched rule itself stays.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-31T10:03:55+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The warning's details quote herdr's own refusal, which tells the reader to switch runner, against R8

R8 limits the rule to fr's own words and quotes the runner's text as the runner's, with a remark on its advice.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-31T10:03:55+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: Note has no stable identity, so its details cannot stay open over a reload when its text changes

Note has a constant key, one note for each key, and the element id is made from it.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-31T10:03:55+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: R9's landed or were cancelled misdescribes abandoned and left-scope batches past 24 hours

R9 says batches out of flight for over 24 hours.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-31T10:03:55+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: Scenario world: no merged PRs for the archived batches in the stub forge, no herdr stub, and the walk order is not set

The Verification section lists the forge, fr branch and herdr fixtures the scenario adds, and the order.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-31T14:24:03+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenario and the screenshots cover every row before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)

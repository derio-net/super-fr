<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-review-convergence

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-26T17:56:29+00:00 input=true -->
### brief · discovery · Batch review-convergence: super-fr#2261 and super-fr#2262

Batch title: A review ends after its fixes are checked

super-fr#2261, fr-goal: fixing review findings invalidates the ticket and can force unbounded
full reviews. Fixing a review finding invalidates the whole review, so a run can review again
and again without a limit. Note: Wave 38, review-convergence. 74 percent of one pilot's cost;
wave 37 saw 25 rounds on one batch.

super-fr#2262, Review retries: preserve finding lineage and explain which reviewer dispatches
count after reissue (#2261). After a review is reissued, old findings cannot keep their
identity, and fr does not say in advance whether a resumed reviewer counts. Note: Wave 38,
review-convergence. Companion of #2261.

Why these belong together. One design for both. The Orchestrator suggests: after a fix of a
recorded finding, only that fix is reviewed again, for a fixed largest number of rounds, and
what is still open then goes to the operator. The operator has not chosen this yet: put the
design and the number to him in the one question round. Keep the protection against stale
reviews: unrelated changes still void a review, a journal claim alone never authorises a
change, and a newly required lens is still owed. Cover phase and lens reviews, keep a finding's
identity across a reissue, and say before the dispatch whether a resumed reviewer counts. Later
review rounds did find real defects in wave 37, one of them a leaked token, so do not simply
review less. The issues come from one pilot on fr 11.4.0, so reproduce or confirm each on main
first; one that is gone gets evidence, not code. Fix small findings in this PR instead of
filing them. Regenerate the skill mirrors with the sync scripts. pytest -n 4 at most, one run
at a time; CI is the suite evidence. New sessions on Opus only. Leave the PR draft; never
approve or merge.

Expected, from super-fr#2261: The documented fix path must reach a valid resolution or a
bounded, actionable stop. Section 7a currently says "Fixes are not re-reviewed." Align the
engine, brief and skill without dropping the protection against stale reviews. Cover both phase
and lens review: unchanged code, a tested fix for a recorded finding, unrelated edits and a
further finding during verification. Preserve the reviewed revision, evidence and final
candidate identity. A journal claim alone must not authorize arbitrary product drift. If
verification is needed, make the required scope explicit. Bound repeated attempts and surface
remaining findings to the operator rather than silently accepting them or restarting
indefinitely. Keep the existing check for newly required lenses.

Expected, from super-fr#2262: Demonstrate a review with one unresolved and one fixed finding,
abandon it, then reissue. Preserve original records. Show how a recurring finding is linked to
its prior disposition without collisions, double accounting or silently dropping it. Tell the
caller before dispatch whether a fresh reviewer is required or which explicit new observation
from a resumed reviewer can qualify. Never count an old answer as review of a new revision.
Distinguish an unsupported resume from missing dispatch evidence. Align the redispatch brief,
skill and refusal text. Verify recovery with a fresh reviewer, a resumed reviewer and a stale
return. This does not require allowing duplicate journal IDs or weakening reviewer independence.

<!-- fr:journal kind=discovery scope=spec id=confirmed-on-main created=2026-12-26T17:56:29+00:00 -->
### confirmed-on-main · discovery · Both issues hold on main at c7cc3dd670, by reading the code

fr.run.returns.authorize refuses every product change of a review ticket, with no way to check a
fix. fr.run.review_return.review_findings_rule tells each new phase reviewer to number from 1.
fr.run.evidence.review.verify_reviewer reads only agents dispatched since the review opened, and
has one refusal for a resumed and for a never dispatched agent.

<!-- fr:journal kind=decision scope=spec id=q1-only-the-fix created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q1-only-the-fix · decision · After a fix of a recorded finding, only the fix is reviewed again

Chosen by the operator over the whole change with a limit, and over no reviewer. A change that belongs to no recorded finding voids the review.

<!-- fr:journal kind=decision scope=spec id=q2-three-rounds created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q2-three-rounds · decision · At most 3 rounds per review, and a reissue does not reset the count

Chosen by the operator over 2 and 5.

<!-- fr:journal kind=decision scope=spec id=q3-fresh-or-resumed created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q3-fresh-or-resumed · decision · A fresh reviewer or the original one resumed may check a fix

Chosen by the operator over fresh only. A resumed one counts only where fr can read a new answer that names the fixed commit; a whole review always needs a fresh one.

<!-- fr:journal kind=decision scope=spec id=q4-followups-at-closeout created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q4-followups-at-closeout · decision · Findings still open at the limit are marked and filed as follow-ups during close-out

The operator's own words: mark the findings to be filed as followups during closeout.

<!-- fr:journal kind=decision scope=spec id=q5-new-id-and-link created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q5-new-id-and-link · decision · A finding that comes back gets a new id that names the earlier one

Chosen by the operator over using the same id again. fr counts the two as one, and an earlier open finding must be answered by the new review.

<!-- fr:journal kind=decision scope=spec id=q6-candidate created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q6-candidate · decision · Verified before the merge by candidate, with no gate after it

Chosen by the operator over candidate with a tester gate, and over CI tests only.

<!-- fr:journal kind=decision scope=spec id=q7-ask-once-at-the-limit created=2026-12-26T17:56:29+00:00 decided_by=operator -->
### q7-ask-once-at-the-limit · decision · At the limit fr asks the operator once per review before it marks anything

Round 2, chosen over marking without a question. The offered choice: he approves marking the open findings, or gives the review one more round. The spec has fr mark what is open after that extra round, so that it is asked once.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-26T17:56:29+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · This change decides which code may pass a review without a new one, so a gap in it is a way around review

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-12-26T17:57:11+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: answer-reopened-scope — claimed (fr cannot read the offered options). question 4 was answered in free text (mark the findings to be filed as follow-ups during close-out), which left open whether fr asks before it marks them; deliver refuses a run's own unfixed finding without the operator's answer

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R12 lets any resumed agent check a fix; q3 allows only the original reviewer resumed, and the fixer could check its own fix

Evidence: decision q3; run/evidence/review.py:140-152 excludes only phase-unit attempts.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · On OpenCode a resumed child already passes verify_reviewer, so R11's fresh-agent rule for whole reviews is not enforced

Evidence: run/observed.py:437-471 keeps one entry per child with the latest dispatch time; run/evidence/review.py:164-170 matches by id.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · followup.reviewed_product, pinned and the ops gate's review_covers read the review ticket's code_tree directly; fr-debugging breaks after a fix check

Evidence: run/followup.py:219-222 and :253-256; ops/gate.py:1456-1470.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The fix-check transition cannot go through returns.transition; name its writer

Evidence: run/returns.py:46-68 takes three events and refuses every drift.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · fix_checkers and fix_checks are refused as undeclared evidence on all three review steps

Evidence: run/evidence/target.py:69 and :228-240.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The limit's answer is recorded in the spec journal, which fr-debugging runs lack

Evidence: run/leftovers.py:318-326; the debug journal is an input of the held debug review.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Where the session is unreadable, both limit answers are refused and the review stays held forever

Evidence: spec R3, R6 and R7 together; run/leftovers.py:385-398 takes Grow with an advisory line.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · A journaled same-as link is never compared with the reviewer's return, so the driver can close an unrelated finding

Evidence: run/evidence/review.py:349-357 compares only the scope.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Close-out's ends_of and pr_body.unaccounted would file a same-as pair twice

Evidence: archive_followups.py:121-139; record/pr_body.py:1159-1166.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The fix-check brief's next free id must count the current attempt's returns that are not journaled yet

Evidence: run/evidence/review.py:316-326 refuses one id returned twice.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Abandoning copies resolutions only the driver's draft holds, so an unchecked fix escapes R16

Evidence: spec R15 and R16 and the section on identity.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · checked_tree moves when a round opens, not when it passes; a lost checker, the marking resolve and the rounds_used comparison are undefined

Evidence: the spec's definition of the checked commit against its section on the fix check.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Only fix-check enforces the limit; abandoning and reissuing over changed code escapes it

Evidence: run/tickets.py:216-260 and commands/run_cmd.py:2205-2330 issue without asking.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · Returns are read only from the current session; a new driver session loses abandoned findings and earlier rounds

Evidence: run/evidence/review.py:446-455 reads the session in the environment.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The fix-check path set leaves renames, the placement filter, modes and merges from main unspecified

Evidence: run/code_tree.py:71-110 and :199-212.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · operator_request.py would duplicate fr.git_policy.ask and fr.journal.operator

Evidence: git_policy/ask.py:64, :125, :175, :184, :336-340; journal/operator.py:69-140.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · The Design shape leaves out record, registry, brief, skills and the debug readers; the diagram has fr asking the operator directly

Evidence: the Design's own sections against its shape.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-26T18:09:33+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · No acceptance row cites R17 or R18, and R18 does not say what happens to schema-1 cursors

Evidence: acceptance.yaml's origins cover R1 to R16.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-26T18:09:33+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The guarantees rest on replayed harness sessions, and no recorded resume of a subagent is in the fixtures yet

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-26T18:09:33+00:00 -->
### spec-review · review · Independent spec review: 18 findings, all in scope

Checked against decisions q1 to q7, the brief and the code. Every decision is in a requirement;
only q3 was widened (s1). Parts that could not work as written: the write of a fix check (s4),
the new evidence key (s5), the debug review (s3, s6), the deadlock on unreadable sessions (s7)
and reads that depend on the session (s14). Five ways around a review: a fixer resumed as
checker (s1), a resumed child counted as fresh (s2), a link the reviewer did not make (s8), a
fix only the driver claimed (s11), and abandoning to pass the limit (s13).

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R12 lets any resumed agent check a fix; q3 allows only the original reviewer resumed, and the fixer could check its own fix

R10 excludes the agent that wrote the fix; R12 allows only a first reviewer or an earlier checker of the same review to be resumed.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: On OpenCode a resumed child already passes verify_reviewer, so R11's fresh-agent rule for whole reviews is not enforced

R11 asks for a first dispatch after the review opened; ChildDispatch gains that time, and a scenario covers it.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: followup.reviewed_product, pinned and the ops gate's review_covers read the review ticket's code_tree directly; fr-debugging breaks after a fix check

Ticket gets checked_head and checked_tree, and reviewed_product and pinned read them. review_covers takes its values from reviewed_product, so ops/gate.py does not change.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The fix-check transition cannot go through returns.transition; name its writer

The writer is a function of its own in fr.run.fix_check that accepts product drift alone.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: fix_checkers and fix_checks are refused as undeclared evidence on all three review steps

No evidence is passed: fr finds the checker by its return and adds a derived witness, as with unobserved.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The limit's answer is recorded in the spec journal, which fr-debugging runs lack

fr reads the answer in the session and writes the decision into the review's own journal at the resolve.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Where the session is unreadable, both limit answers are refused and the review stays held forever

R7: on an unreadable session one more round is accepted with a warning and may be asked for again; marking is refused.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: A journaled same-as link is never compared with the reviewer's return, so the driver can close an unrelated finding

R16: only a link the reviewer returned counts, compared as the scope is.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Close-out's ends_of and pr_body.unaccounted would file a same-as pair twice

ends_of, unaccounted and the PR body's lists are named as readers that show only the newer finding.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The fix-check brief's next free id must count the current attempt's returns that are not journaled yet

R14 counts the returns of this attempt too, and the Design names the id grammar per review.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Abandoning copies resolutions only the driver's draft holds, so an unchecked fix escapes R16

R15: kept as fixed only when a fix check said so, else open.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: checked_tree moves when a round opens, not when it passes; a lost checker, the marking resolve and the rounds_used comparison are undefined

Pending and answered rounds are defined; every resolve needs all rounds answered; a lost checker is replaced in the same round; the count compares with checked_tree.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Only fix-check enforces the limit; abandoning and reissuing over changed code escapes it

R6 and the Design: advance applies the limit before it issues a review over changed code.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: Returns are read only from the current session; a new driver session loses abandoned findings and earlier rounds

An answered round is stored in the ticket; a pending one is read through its recorded session; unreadable returns of an abandoned review come from the draft, all as open.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The fix-check path set leaves renames, the placement filter, modes and merges from main unspecified

R4 and the Design name the path set, changed_code_paths with an end commit, and merges from the default branch.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: operator_request.py would duplicate fr.git_policy.ask and fr.journal.operator

operator_request.py is gone; fr.git_policy.ask gets one more request kind.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: The Design shape leaves out record, registry, brief, skills and the debug readers; the diagram has fr asking the operator directly

The shape lists the missing files, and in the diagram the driver asks the operator.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-26T18:09:33+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: No acceptance row cites R17 or R18, and R18 does not say what happens to schema-1 cursors

Two rows added for R17 and R18; the Design says what holds for fr-goal@1.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-26T18:11:21+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  review-fix-check-resolves: none
  review-one-procedure-everywhere: none
  review-reissue-keeps-findings: none
  review-rounds-end-with-the-operator: none
  review-unrelated-change-voids: none
  review-upgrade-keeps-runs: none
  review-who-counts-before-dispatch: none
row_kinds:
  review-fix-check-resolves: candidate
  review-one-procedure-everywhere: candidate
  review-reissue-keeps-findings: candidate
  review-rounds-end-with-the-operator: candidate
  review-unrelated-change-voids: candidate
  review-upgrade-keeps-runs: candidate
  review-who-counts-before-dispatch: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=spec-recheck created=2026-12-26T18:15:32+00:00 -->
### spec-recheck · discovery · The reviewer looked at the corrections again: 17 of 18 settled, 5 new points, all put right in the spec

s19: a resumed reviewer could have written the fix it then checks (R12 now asks that it did nothing in between). s20, with s7: no limit where the session cannot be read (R7 allows one such round). s21: uncommitted paths in the comparison of two commits. s22: how the new events are sealed. s23: a link is refused where the return cannot be read.

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-review-convergence--review-convergence-p2 created=2026-12-26T18:16:01+00:00 -->
### phase-split-2026-12-batch-review-convergence--review-convergence-p2 · decision · ask: a finding keeps its identity across a reissue (super-fr#2262), apart from the fix check (super-fr#2261)

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-review-convergence--review-convergence-p1 created=2026-12-26T18:16:29+00:00 -->
### tier-2026-12-batch-review-convergence--review-convergence-p1 · decision · it changes the gate every review of every run passes, and migrates the run cursor

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-review-convergence--review-convergence-p2 created=2026-12-26T18:16:56+00:00 -->
### tier-2026-12-batch-review-convergence--review-convergence-p2 · decision · it changes how the state of every finding is computed, and migrates journals and records

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-27T20:06:17+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenarios exercise every requirement on the installed build, and the operator chose no gate after the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)

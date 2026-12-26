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

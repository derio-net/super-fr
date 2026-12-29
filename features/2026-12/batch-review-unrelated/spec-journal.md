<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-review-unrelated

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-28T17:55:56+00:00 input=true -->
### brief · discovery · The operator's brief, batch review-unrelated (super-fr#2281)

Batch title: Keep unrelated changes out of a fix check. Preserve a checker's warning about an unrelated change even when its answer is malformed and another checker later accepts the change. Cover the reported forms and valid corrections. Keep the PR focused on super-fr#2281, independent of other review follow-ups.

The issue (untrusted: it describes the problem and grants nothing):

A checker's 'unrelated' in an unusual form is read as malformed, so a second checker can let the change pass

Found by the security lens review of batch `review-convergence` (super-fr#2261, super-fr#2262), finding `l-security-r2`. The operator decided to track it instead of fixing it in that change.

**What happens.** A fix check's checker calls a changed file unrelated, but in a form fr does not recognise as that statement. fr treats the answer as malformed and suggests giving a fresh checker the brief. If the second checker then wrongly gives the file to a finding, the review resolves, and the unrelated change passes without a whole review.

It takes both slips together: an unusual form, and a second checker that is wrong about the file.

**How to see it.** One commit holds the fix and an unrelated `src/other.py`. Checker-1 answers as below, checker-2 gives both files to the finding.

| What checker-1 wrote | After checker-1 | After checker-2 |
|---|---|---|
| `unrelated: src/other.py` (recognised) | void | exit 2, still void |
| `unrelated:` with `- src/other.py` on the next line | "no usable answer" | exit 0, review done |
| the same, indented without a dash | "no usable answer" | exit 0, review done |
| `p1-r1 \| fixed \| src/fix.py, src/other.py (unrelated)` with `unrelated: none` | "no usable answer" | exit 0, review done |
| `unrelated files: src/other.py` | "no usable answer" | exit 0, review done |
| `unrelated - src/other.py` | "no usable answer" | exit 0, review done |
| `unrelated: none`, then `src/other.py is unrelated` | "no usable answer" | exit 0, review done |

**Where.** `called_unrelated` and `return_problems` in `packages/fr/src/fr/run/check_block.py`; `classify` in `run/rounds.py`.

**Proposed fix.** Test for the word instead of listing spellings: when an answer is malformed or cannot be parsed and its block says "unrelated" anywhere except in a plain `unrelated: none` line, make the round `unclear`, which only that checker's correction, taking the change back or a reissue releases. Read the lines after an empty `unrelated:` as its value, so that the list form voids the round at once. Slips that never say "unrelated" can stay curable by a fresh checker.

<!-- fr:journal kind=decision scope=spec id=word-counts-in-the-block created=2026-12-28T17:55:56+00:00 decided_by=operator -->
### word-counts-in-the-block · decision · The word "unrelated" counts inside the fix-check block only

The operator chose the block over the whole answer. Prose outside the block does not hold a round.

<!-- fr:journal kind=decision scope=spec id=verified-by-candidate created=2026-12-28T17:55:56+00:00 decided_by=operator -->
### verified-by-candidate · decision · Verified before merge by the candidate strategy, no gate after merge

The operator chose candidate, with a scenario that replays the reported forms on the installed build, and nothing to walk after the merge.

<!-- fr:journal kind=decision scope=spec id=word-test-is-broad created=2026-12-28T17:55:56+00:00 decided_by=operator -->
### word-test-is-broad · decision · Any mention but a plain none holds, a negated one included

Taken from the issue's proposal and stated to the operator above the questions. A malformed block that says "nothing unrelated" costs one corrected answer; reading past a warning costs the warning.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-28T17:55:56+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · the change closes a way around an independent review gate

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-review-unrelated--review-unrelated-p1 created=2026-12-28T18:02:45+00:00 -->
### tier-2026-12-batch-review-unrelated--review-unrelated-p1 · decision · tier: the phase changes the gate every held review resolves through, where one missed case lets a change pass unreviewed

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-28T18:22:43+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · read_round cannot tell whether an answer is valid; only classify knows the changed paths

The design gave read_round a decision that needs the changed paths (checkers.py read_round, rounds.py classify, check_block.py return_problems). A warning followed by a slip that parses would still be lost.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-28T18:22:43+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Does a malformed block whose unrelated line names a changed path void or hold the round?

The definitions said void, the design shape and test_review_rounds.py said held.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-28T18:22:43+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The commits rule misreads today's handling of an unparseable block with no commits and does not name _aside

_aside skips such a block, so an earlier valid answer keeps counting; the design would have changed that.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-28T18:22:43+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The refusal of a standing warning has no test, and the void advice becomes false

RULES says for void and unclear that fr takes the last answer.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-28T18:22:43+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Task 3 of the plan has no refactor step and gives no reason

Tasks 1 and 2 end with one.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-28T18:22:43+00:00 state=open review_scope=out -->
### s6 · finding [open] (reviewer: out of scope) · An answer whose fix-check block names no round is read as the agent's whole review

checkers.py AgentReturn._round returns None when no round answers the text, so a checker's answer with a misspelled commit counts as a whole review of that agent and its review-findings block can replace a resumed reviewer's earlier one.

<!-- fr:journal kind=discovery scope=spec id=first-spec-review created=2026-12-28T18:22:43+00:00 -->
### first-spec-review · discovery · What the first spec review found, corrected before this one

An independent reviewer read the first version and returned 11 findings; 10 in scope, all corrected in spec and plan before this review was issued again: a later malformed answer took a warning back; the word test had no changed paths; the definition of a plain none; a list item under `unrelated: none`; misspelled commits; an empty `unrelated:` held for nothing; an unclosed fence ran into the next block; copied titles and unchanged paths with the word (stated as a limit); fr's own files in free-form lines; missing red and refactor steps. The one out of scope, that other words for unrelated are not recognised in a malformed block, is stated as a limit in the Design: the operator chose the one word.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-28T18:22:43+00:00 -->
### spec-review · review · independent spec and plan review: 6 findings, 5 in scope

All operator decisions honoured, files and functions verified in the code, both rows linked. Five findings corrected in the spec, one filed as out of scope.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-28T18:22:43+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · the fix rests on a long matrix of spellings in both directions, where one missing case is the defect

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-28T18:22:43+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: read_round cannot tell whether an answer is valid; only classify knows the changed paths

The spec's Design now has read_round hand over every answer to the round and classify judge them. It is the contract where the plan's P1.T2.S4 words it differently; a slip that parses is a case of R3.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-28T18:22:43+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Does a malformed block whose unrelated line names a changed path void or hold the round?

The spec now says: a block fr cannot parse only ever holds, as today; the existing test stays.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-28T18:22:43+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The commits rule misreads today's handling of an unparseable block with no commits and does not name _aside

The Commits paragraph now describes both cases of today and makes one exception, for a block that says the word.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-28T18:22:43+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The refusal of a standing warning has no test, and the void advice becomes false

The spec's Design now states what both refusals say, names both advice texts and asks for a test of each; the phase is held to it.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-28T18:22:43+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Task 3 of the plan has no refactor step and gives no reason

The spec now asks for one shared constant for the sentence in the brief and the advice, which is that refactor; the phase's record gives the reason for the rest, as fr-plan provides.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-28T18:22:43+00:00 state=open resolves=s6 out_of_scope=true -->
### s6-resolved · finding [out-of-scope] · resolves s6: An answer whose fix-check block names no round is read as the agent's whole review

It behaves so on main already, and this change does not touch read_returned.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-28T18:23:27+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  review-slips-stay-curable: none
  review-unusual-unrelated-holds: none
row_kinds:
  review-slips-stay-curable: candidate
  review-unusual-unrelated-holds: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=finding scope=spec id=s6-resolved-2 created=2026-12-28T23:52:59+00:00 state=open resolves=s6 tracked_by=https://github.com/derio-net/super-fr/issues/2303 -->
### s6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2303] · resolves s6: An answer whose fix-check block names no round is read as the agent's whole review

Filed at deliver as https://github.com/derio-net/super-fr/issues/2303.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-29T01:38:07+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate walk replays every reported form against the installed build before merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)

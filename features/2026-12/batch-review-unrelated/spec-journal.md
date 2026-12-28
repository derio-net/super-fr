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

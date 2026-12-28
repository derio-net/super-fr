---
fr_schema: 4
---
# A checker's "unrelated" is never lost to its form

A fix check asks an independent checker whether each finding is fixed and whether any change in the
round belongs to no finding (spec `2026-12-batch-review-convergence`, R3, R4). A change it calls
unrelated voids the review. fr hears that only in a few spellings. In any other one the answer counts
as malformed, which means "no usable answer": a replacement checker may then answer the same round,
and when that one is wrong the change passes although an independent agent warned about it
(super-fr#2281).

Confirmed on `main` at `7f94aefe2f0c`. Each block below, followed by a second checker that calls
`src/other.py` part of the fix, let the round pass:

| What the first checker wrote | fr read it as |
|------------------------------|---------------|
| `unrelated:` and `- src/other.py` on the next line | no usable answer |
| the same, indented and without the dash | no usable answer |
| `p1-r1 \| fixed \| src/fix.py, src/other.py (unrelated)` with `unrelated: none` | no usable answer |
| `unrelated files: src/other.py` | no usable answer |
| `unrelated - src/other.py` | no usable answer |
| `unrelated: none`, then `src/other.py is unrelated` | no usable answer |

The operator decided: the word counts inside the `fix-check` block, not in the prose around it.

**Words used here.** A round is *held* when a checker called something unrelated and fr cannot tell
which changed path it means (the state `unclear` in `fr.run.rounds`). A held round is released by that
checker's corrected answer, by taking the change back, or by a reissued review. Another checker never
releases it. A *plain none* is an `unrelated:` line whose value is `none`, in any case, with the
backticks, list dash, emphasis or full stop fr already tolerates.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | After an `unrelated:` line with no value, the lines that follow are its value, one path or comma-separated paths per line, with or without a list dash or star, until the next `from:`, `to:` or `unrelated:` line, a finding line, or the end of the block. A changed path given this way voids the round exactly as on the line itself. |
| R2 | When a checker's `fix-check` block is malformed, for whatever reason, and any of its lines other than a plain none contains the word "unrelated" in any case, the round is held. This includes a block fr can parse but that is no valid answer to the round. |
| R3 | A round held under R2 is released only as every held round is: by that checker's valid correction, by taking the change back, or by a reissue. A second checker's valid answer does not release it. The refusal quotes what the checker wrote and names these ways out. |
| R4 | A changed path that merely contains the word, such as `src/unrelated.py`, does not hold a round by being named, and neither does a line that calls only fr's own files unrelated. |
| R5 | A malformed block that never says the word outside a plain none stays what it is today: no usable answer, which the same checker may correct or a fresh one may replace. A valid block is read as today. |
| R6 | The brief a checker gets says that the word "unrelated" belongs only on the `unrelated:` line, because anywhere else in the block it holds the round. |

## Design

All of it is in the engine that reads a checker's return, `packages/fr/src/fr/run/`.

**The list form (R1).** `parse_fix_check` keeps collecting into `unrelated` after an empty
`unrelated:` line. Items lose one leading `- ` or `* `; an item that is `none` is dropped. A line that
contains `|` ends the list and is read as a finding line, so a finding is never swallowed.

**The word test (R2, R4).** `called_unrelated(text, changed)` returns the lines of the last block that
say the word. It replaces today's test, which knows two spellings. It drops a plain none, then removes
from the line the changed paths and fr's own paths that contain the word, matched whole, longest
first, and then looks for the word in what is left. A path is removed only when it holds the word and
is more than the word, so a file called `unrelated` cannot hide a warning. Other paths are not touched.
A line that calls only fr's own files unrelated is dropped, as `Changed.apart` does today.

The test is deliberately broad: "nothing unrelated here" in a malformed block also holds the round.
That costs one corrected answer; the other direction costs a warning.

**Where it applies.** There are two ways to be malformed. A block that cannot be parsed reaches the
test as today. A block that parses but has other problems (an unknown path, a missing finding line)
is judged in `return_problems`, which now puts the lines into `unclear` when it found something
malformed and no structured `unrelated:` problem already. The block carries its own text for this.
An empty `unrelated:` with nothing after it says the word and names nothing: in a malformed block it
holds, in a valid one it is accepted as today.

**One reading of the block.** The text the test sees and the text the parser sees come from one
helper. For a block whose fence never closes it is everything up to the next line that is only a
fence, so three backticks inside a line do not hide what follows them.

**Release (R3).** Nothing changes in `rounds.classify`: void comes first, then unclear, then whole
answers. `unclear` is already the state another checker cannot replace. Only the advice text gains the
sentence of R6.

## Design shape

```text
packages/fr/src/fr/run/
  check_block.py
    parse_fix_check     ~ an empty `unrelated:` takes the lines after it      (R1)
    called_unrelated    ~ any line that says the word, less plain none
                          and changed paths that merely contain it          (R2, R4)
    return_problems     ~ malformed + the word -> unclear, not malformed      (R2)
  checkers.py           ~ passes the changed paths to the word test
  rounds.py, fix_check.py ~ brief and advice: write the word nowhere else     (R6)

one checker's block
  valid ----------------------------------------> answer          (as today)
  a changed path under unrelated: --------------> void            (+ list form)
  malformed, says "unrelated" ------------------> HELD: only its own correction,
                                                  taking the change back, or a reissue
  malformed, never says it ---------------------> no usable answer (as today)
```

## Verification

strategy: candidate

The installed build replays the six blocks of the table, each followed by a second checker that
accepts the change, and then a valid correction that releases the round.

## Test Plan

Nothing to walk: the candidate walk replays every reported form against the installed build before merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-review-unrelated--review-unrelated | `derio-net/super-fr` | `2026-12-batch-review-unrelated--review-unrelated` | — |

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

**Words used here.** A checker's *warning* is an answer to the round that calls a change unrelated: it
voids the round when fr can tell which changed path it means, and *holds* it when fr cannot (the state
`unclear` in `fr.run.rounds`). A *plain none* is an `unrelated:` line that names nothing: its value is
empty or `none`, in any case. The spaces, backticks, list dash and emphasis marks around the key and the
value, and a full stop, do not count. That is a little wider than today, where `**unrelated:** none` in
a malformed block holds the round. A line with list items under it (R1) is no plain none.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The lines after an `unrelated:` line with no value are its value, one path or comma-separated paths per line, with or without a list dash or star. After `unrelated: none` this holds for list items only (`- ` or `* `). The value ends at the next `from:`, `to:` or `unrelated:` line, at a line that contains `\|`, or at the end of the block. A changed path given this way voids the round exactly as on the line itself. |
| R2 | When a checker's `fix-check` block is malformed, for whatever reason, and any of its lines other than a plain none contains the word "unrelated" in any case, the round is held. This includes a block fr can parse but that is no valid answer to the round, and a block whose commits are missing or misspelled, as long as it names no commit but the round's own and comes from an agent that may check the round. |
| R3 | A checker's warning stands until that same checker gives a valid answer to the round, the change is taken back, or the review is reissued. This holds for a round it voided and for one it held. Nothing else releases it: not a second checker's valid answer, not a later answer of the same checker that is malformed or about another commit. The refusal quotes what the checker wrote and names these ways out. |
| R4 | A changed path, or one of fr's own, that merely contains the word, such as `src/unrelated.py`, does not hold a round by being named. An `unrelated:` value that names only fr's own files does not either. |
| R5 | A malformed block that never says the word outside a plain none stays what it is today: no usable answer, which the same checker may correct or a fresh one may replace. A valid block is read as today. |
| R6 | The brief a checker gets, and the refusal of a held round, say that the word "unrelated" belongs only on the `unrelated:` line, because anywhere else in the block it holds the round. |

## Design

All of it is in the engine that reads a checker's return, `packages/fr/src/fr/run/`.

**The list form (R1).** `parse_fix_check` keeps collecting into `unrelated`. Items lose one leading
`- ` or `* `; an item that is `none` is dropped. A line with `|` ends the list and is read as a finding
line, so a finding is never swallowed. Any other line after `unrelated: none` is refused as today, and
R2 judges it.

**The word test (R2, R4).** `called_unrelated(text, changed)` returns the lines of the last block that
say the word. It replaces today's test, which knows two spellings. It drops a plain none. For a line
whose key is `unrelated` it reads the value with `Changed.apart`, so that fr's own files say nothing.
In any other line it removes the changed paths and fr's own that contain the word and are more than the
word, matched whole, longest first, and looks for the word in what is left. A file called `unrelated`
therefore cannot hide a warning.

The test is deliberately broad: "nothing unrelated here" in a malformed block also holds the round, and
so does a copied finding title or an unchanged path with the word in it. That costs one corrected
answer; the other direction costs a warning. Other words for the same thing ("belongs to no finding")
are not recognised in a malformed block. The brief asks for the one word.

**Where it applies.** `read_round` runs before the changed paths are known, so it no longer calls the
word test. It hands over the text of a block it cannot parse, and `classify`, which knows the changed
paths, judges it. A block that parses but has other problems (an unknown path, a missing finding line)
is judged in `return_problems`, which puts the lines into `unclear` when it found something malformed
and no structured `unrelated:` problem says it already. The block carries its text for this. One
function gives both kinds the same three lists: void, unclear, malformed.

**Commits (R2).** Today a block that does not name the round's last commit is "about another commit",
also when it says `to: HEAD`, gives six characters or leaves the line out. Such a block now reaches the
word test when no commit it names (seven or more hex characters) is another than the round's two. When
it says the word it holds the round; otherwise it is refused as today. A block that names another
commit is about that one, as today.

**A warning stands (R3).** Today `read_round` judges only each agent's newest answer, so a checker that
warned and then slips takes its warning back. Now, when the newest answer is not a valid one for this
round, `read_round` also hands over the agent's earlier answers to it, and `classify` goes back to the
latest that is valid or a warning. A warning found there decides, and the refusal also says what is
wrong with the newer answer. Without one, everything is as today. The order in `classify` stays: void,
then unclear, then whole answers.

**One reading of the block.** The text the test sees and the text the parser sees come from one helper.
For a block whose fence never closes, it ends at the next line that opens or closes any fence, so the
`review-findings` block after it is never part of it, and three backticks inside a line do not cut it
short. Prose between such a block and the next fence counts as the block: fr cannot tell them apart.

## Design shape

```text
packages/fr/src/fr/run/
  check_block.py
    parse_fix_check     ~ the lines after `unrelated:` are its value          (R1)
    called_unrelated    ~ any line that says the word, less plain none
                          and paths that merely contain it                (R2, R4)
    return_problems     ~ malformed + the word -> unclear                     (R2)
  checkers.py
    read_round          ~ hands over the text of a broken block, one with
                          misspelled commits, and an agent's earlier answers
  rounds.py
    classify            ~ judges those with the changed paths; a warning
                          stands until its author answers validly         (R2, R3)
  rounds.py, fix_check.py ~ advice and brief: write the word nowhere else     (R6)

one checker's answers to the round, newest first
  valid ----------------------------------------> answer          (as today)
  a changed path under unrelated: --------------> void            (+ list form)
  malformed, says "unrelated" ------------------> held
  malformed, never says it ---------------------> look at its earlier answers:
                                                    a warning ----> void or held
                                                    none ---------> no usable answer
```

## Verification

strategy: candidate

The installed build replays the six blocks of the table, each followed by a second checker that
accepts the change, then a malformed correction that does not release the round and a valid one that
does.

## Test Plan

Nothing to walk: the candidate walk replays every reported form against the installed build before merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-review-unrelated--review-unrelated | `derio-net/super-fr` | `2026-12-batch-review-unrelated--review-unrelated` | — |

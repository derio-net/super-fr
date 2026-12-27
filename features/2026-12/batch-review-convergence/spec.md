---
fr_schema: 4
---
# A review ends after its fixes are checked

fr issues a review over one commit. When the reviewer finds a defect and the run fixes it, the
commit moves and fr refuses the review: "issued product code changed; abandon and reissue". The
reissued review reads everything again, may find something else, and that fix voids it once more
(super-fr#2261). Nothing limits this. In one pilot it took 19 final review attempts and 74 percent
of the run's cost. Some of the later rounds did find real defects, so reviewing less is no answer.

The reissue also loses track of what was found (super-fr#2262). The phase review's brief tells a new
reviewer to number from 1 again, which collides with the ids already in the journal. And a reviewer
that was sent back to work gets the same refusal as one that was never dispatched.

Both were confirmed on `main` at `c7cc3dd670`: `fr.run.returns.authorize` refuses every product
change of a review ticket, `fr.run.review_return.review_findings_rule` says "k from 1", and
`fr.run.evidence.review.verify_reviewer` looks only at agents dispatched after the review opened.

The operator decided on 2026-12-26: only the fix is reviewed again; at most 3 such rounds; a resumed
reviewer may do it where fr can read its new answer; what is still open then goes to him, once; a
finding that comes back gets a new id with a link to the old one.

**Words used here.** A *review* is the held unit of `review-phase`, `lens-review` or fr-debugging's
`review`. A *fix check* is one round in which an independent agent reads the change since the last
commit that was reviewed or checked. A round is *pending* until fr has read a valid return for it,
then it is *answered*. The *checked commit* is the one the last answered round ended at, or the commit
the review was issued over when there is none.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | While a review is held, the run may open a fix check for findings that review returned. It names the findings and covers the change from the checked commit to the current commit. The code must be committed. The review stays open: its ticket, its first reviewers and its evidence are kept. This holds for the phase review, the lens review and fr-debugging's review, and everything that later asks which code was reviewed gets the checked commit. |
| R2 | A review resolves over changed code only when fix checks cover every change since it was issued, one after the other without a gap, every one of them is answered, and the last one ends at the code as it stands. This also holds when findings are marked under R8. With no change it resolves as before. |
| R3 | A fix check counts only through the checker's own return, read by fr. The return names both commits, says for each named finding whether it is fixed or still open, and gives the files that belong to each. A journal entry or a record never stands in for it. Where fr cannot read the return, no fix check is accepted and the brief says so beforehand: changed code then needs a whole new review. |
| R4 | A change that belongs to no named finding voids the review. fr refuses when a changed file is given to no finding, or when the checker says that a change is unrelated, and names the files and the way forward: abandon and reissue. Every changed code path counts, also a deleted, renamed or mode-only one, and a merge from the default branch. |
| R5 | The checker may raise new findings. They are recorded like the review's own, and one tagged `in` must be fixed and checked in a further round, or handled under R7. |
| R6 | A review has at most 3 rounds. A round is a fix check, or a whole new review issued because the code changed. The count belongs to the unit, so abandoning a review does not reset it, and fr applies the limit also before it issues such a new review. A reviewer or checker that was lost is replaced in the same round, at no cost. A round that was answered counts also when its fix is taken back. |
| R7 | When a round beyond the limit is asked for, or the review is resolved with `in` findings open after the last one, fr writes nothing, lists the open findings and asks the operator once per review: mark them as follow-ups, or allow one more round after which whatever is still open is marked. Marking covers exactly the findings the question listed: an `in` finding that a later review returns is asked about in a question of its own. The answer is bound to a request id and read by fr in the session. Where fr cannot read the session, one more round is accepted once per review with a warning, because it only adds review, and marking is refused; after that round the review stays held until the operator answers in a session fr can read. Without an answer the review stays held. |
| R8 | Findings marked under R7 are recorded out of scope as the operator's decision. `deliver` accepts them without filing them first, the PR body lists them as known open defects, and close-out files each as an issue. They can be marked only while the code is the checked commit's. |
| R9 | A lens that a fix makes necessary is still owed: the lens set is computed again at the resolve, and a lens in it without a reviewer is refused as today. One fix check covers all lenses whose findings it names, and the checker is given the text of each of those lenses. |
| R10 | The agent that wrote the phase, any phase executor, and an agent that was sent to write the fix can never be a checker. |
| R11 | Every brief for a review or a fix check says, before the dispatch, who counts: a fresh agent, or also a resumed one on this harness. A whole review always needs a fresh agent, first dispatched after the review opened, on every harness. |
| R12 | Only a first reviewer or an earlier checker of the same review may be resumed for a fix check, and only when fr sees that from the issue of the review to the opening of that check it made no call that may have written a file, and did nothing at all after its last answer, so that it cannot have written the fix. What fr cannot tell counts as a write. It counts only when fr reads an answer it gave after that check was opened, and that answer names that check's commits. fr offers this only on a harness for which a real recorded resume is in the test fixtures. |
| R13 | The refusals tell four cases apart and say what to do in each: this session never dispatched that agent; it was dispatched before the review and gave no new answer; it answered, but about another commit; resuming cannot be read on this harness. |
| R14 | Finding ids are never used twice. Every review and fix-check brief gives the next free number, counted over the journal and over everything the reviewers and checkers of this unit returned, in this attempt and in abandoned ones. |
| R15 | When a held review is abandoned or issued again, the findings its reviewers returned are kept in the journal. One is kept as fixed only when a fix check said so; any other is kept as open, whatever the driver's draft says. Nothing already recorded is changed. |
| R16 | A reissued review's brief lists the earlier findings of the unit and their states. The new reviewer must answer each one that is still open: fixed, or still there. A finding that is still there, or has come back, gets a new id that names the old one, and fr then counts the two as one finding with the newer one's state. This holds everywhere, also where findings are filed as issues. Only a link the reviewer returned counts, and only to an earlier finding of the same journal; where fr cannot read the return, a link is refused. fr refuses while an open earlier finding is unanswered. |
| R17 | The fr-goal and fr-debugging skills, the briefs, the refusals and the docs describe one and the same procedure. The sentence "Fixes are not re-reviewed" goes. |
| R18 | Runs that are in progress when fr is upgraded keep working, and a run that never opens a fix check behaves as before. |

## Design

### The fix check (R1, R2, R6)

`fr run fix-check <run-id> --step <id> [--item <unit>] --ticket <t> --revision <r> --fixes <ids>`
opens a round. It takes the ticket and revision a claim takes. It refuses uncommitted code, and an id
that no reviewer or checker of this review returned. Run again for the same commits, it prints the
pending round's brief once more, so that a lost checker can be replaced. If the code moved while a
round had no answer, the round is replaced and not counted.

`returns.transition` refuses any drift, so the write has its own function in the new
`fr.run.fix_check`. It checks the cursor, the revision and the contract as a claim does, refuses any
input that moved, and accepts one kind of drift: product code. It appends a `Transition` with the new
event `fix-check`, whose `results` are `round`, `from`, `to`, `tree`, `findings`, `opened` and
`session`. When fr reads a valid return it appends a second one, `fix-checked`, with the checker's id
and its answer per finding. That happens when the next round is opened and when the review resolves,
so an answered round no longer depends on a session that may be gone. Both events are sealed like a
claim's, in the one write of the command that needed them. A command that refuses writes neither and
reads the return again next time, so the revision the driver holds never moves without fr printing the
new one. A pending round is read through
the session recorded in it. When that cannot be read, the refusal says to have the same round checked
again.

`Ticket` gets `checked_head` and `checked_tree`: those of the last answered round, else
`product_head` and `code_tree`. `product_changed` compares with them. `reviewed_product` and `pinned`
in `fr.run.followup` take the ticket's own values today and change to these; the ops gate's
`review_covers` gets its values from `reviewed_product`. `authorize` settles a pending round first and
then keeps its refusal for any other change. The refusal names both ways: a fix check for a fix,
abandon and reissue for the rest.

`rounds_used` reads the unit's attempts since its last completed one. It counts answered fix checks,
plus abandoned attempts whose successor was issued over code other than their checked tree.
`fix-check` asks it, and so does `advance` before it issues a review over changed code, so the limit
cannot be passed by abandoning. `MAX_ROUNDS = 3` is a constant, not a setting.

### What the checker returns (R3, R4, R5)

The brief carries the text to put into the checker's prompt word for word, with the findings, the
two commits, the next free ids and, for a lens review, the text of each lens concerned. The return
ends with a `fix-check` block, then a `review-findings` block for anything new, in the id grammar of
the review it belongs to: `p<N>-r<k>`, `l-<lens>-r<k>` or `d-r<k>`.

````text
```fix-check
from: <commit>
to: <commit>
p1-r1 | fixed | src/a.py, tests/test_a.py
p1-r3 | open | src/b.py
unrelated: none
```
````

fr finds the checker itself: the agent whose return carries a `fix-check` block with the round's
commits. Nothing is passed for it, so no manifest and no evidence name changes; fr adds a derived
`fix_checks` witness to the unit, as it adds `unobserved`. When two agents answered one round and
differ, fr refuses. It then checks that every named finding has one line, that `unrelated` is
`none`, and that the files given are exactly the changed code paths. Those come from
`fr.run.code_tree.changed_code_paths`, which gets an end commit and then compares only the two
commits, without the uncommitted paths it adds today; it reads git without rename detection and
leaves out only what the placement calls bookkeeping. A finding whose last answer is `open` cannot
be recorded as fixed.

### Who counts (R10 to R13)

`ObservedSession` gains one question: the answers a given agent gave since a moment, each with its
time. `ChildDispatch` gains the time of the agent's first dispatch. A whole review compares that one,
because OpenCode records a resume as another dispatch of the same child and would pass it as fresh.

A fresh checker must be first dispatched after the round was opened. The fix is committed before
that, so an agent that wrote it is never fresh. A resumed one must be a first reviewer or an earlier
checker of this attempt whose own transcript shows no activity after its last answer and before the
round was opened, and only read-only calls since the review was issued. Most reviewers run tests or
scripts, so in practice most checkers are fresh, and the brief says so. Reading a resume starts, per harness, with a transcript of a real one
captured into the fixtures; a harness without one says "fresh agent only" (R12). Hermes cannot be
read, so R3's last sentence applies there.

The one refusal of `verify_reviewer` becomes R13's four, built in one place that both kinds of review
use. The implementer check is shared too.

### At the limit (R7, R8)

The request id, its store and the check of an answer exist in `fr.git_policy.ask`, which gets one
more request kind. The id is bound to the open findings and the checked commit. fr prints the
question and two exact options, `Mark follow-ups <id>` and `One more round <id>`; the driver asks it
with its harness's question tool. fr then reads the answer in the session, when the command is run
again. No journal line is needed while the review is held, which also serves fr-debugging: its only
journal is an input of the held review.

The extra round is one more fix check, or one more whole review. Its own sealed record, the round's
transition or the new ticket, names the answered request, so the same answer covers marking what is
open afterwards and the operator is asked once.

When the review resolves, fr writes the decision and the out-of-scope records of the marked findings
into the review's own journal. `leftover_ids` already accepts an out-of-scope record the operator
answered. `unaccounted` in `fr.record.pr_body` skips a finding named by such a decision, and the
close-out files it with its existing code. Code changed after the last answered round must be checked
or undone first, and fr says so.

### Identity across a reissue (R14 to R16)

`review_findings_rule` for a phase says "continue after the highest", as the lens, spec and debug
rules do, and each rule is given the actual next number. Abandoning a review (`claim --abandoned`,
`advance --redispatch`) first reads the returns of that attempt and adds their findings to the
journal in the same commit: fixed when a fix check said so, else open. When a return cannot be read,
the findings come from the draft step record, all as open, and fr says so. The next ticket is issued
over that journal.

A finding entry gets an optional `same-as=<id>`. In a return it is written at the end of the summary:
`p1-r5 | in | the token is still logged (same as p1-r2)`. The resolve compares the journal's link with
the return, as it does the scope, and refuses one the reviewer did not write.
`effective_finding_states` gives the older finding the state of the newer. The readers that list
findings one by one show and file only the newer: `ends_of` in `fr.archive_followups`, `unaccounted`
and the PR body's lists. An earlier open finding that is now fixed is answered in a `prior-findings`
block: `<id> | fixed | <evidence>`.

### Stored shapes (R18)

| Kind | Version | Why |
|---|---|---|
| `run` | 14 to 15 | the transitions `fix-check`, `fix-checked` and `fix-unread` (a round whose answer can no longer be read, or whose checkers differ, counts, and nothing is taken as checked), what a checker raised, a fix taken back, and the answered request with the findings it marks |
| `journal` | 6 to 7 | `same-as` on a finding |
| `record` | 14 to 15 | `same_as` on a finding item |

Each hop only moves the stamp, because no stored value changes its meaning. The shapes before it are
frozen where the repo's rule on artifact versions asks for that. No workflow manifest gets a new
step, so no run in progress has to be reshaped. A run on the earlier shape (`fr-goal@1`) can open a
fix check when its review has a ticket. One dispatched before tickets existed is not bound to a
commit, so fr says there is nothing to check.

### Words (R17)

`SKILL.md` of fr-goal, sections 6 and 7a, and of fr-debugging describe the fix check, the limit and
who counts. The batch `goal-guidance` edits the first file too, so the change there stays within
those two sections. The mirrors come from the sync scripts.

## Design shape

```diff
  packages/fr/src/fr/
    run/
+     fix_check.py          # rounds, the limit, their writer, the checker's block
      model.py              # checked_head, checked_tree, the new transitions
      returns.py            # authorize: a checked fix passes, other changes void
      tickets.py            # the limit before a review is issued again
      review_return.py      # next free id, same-as, prior-findings
      brief.py              # who counts, earlier findings, the next id
      observed.py           # answers an agent gave, its first dispatch
      code_tree.py          # changed code paths between two commits
      followup.py           # the debug review's checked code
      evidence/review.py    # who counts, and the four refusals
      evidence/lenses.py    # ids and prior findings of a lens review
    git_policy/ask.py       # one more kind of request
    journal/model.py        # same-as, folded into the finding's state
    record/                 # same_as in a record; marked defects in the PR body
    archive_followups.py    # one issue for a linked pair
    artifacts/registry.py   # run 15, journal 7, record 15
    commands/run_cmd.py     # fr run fix-check, findings kept on abandon
  plugins/super-fr/skills/  # fr-goal and fr-debugging, one procedure
```

```mermaid
sequenceDiagram
  participant D as driver
  participant F as fr
  participant C as checker
  participant O as operator
  D->>F: fr run fix-check (fixes p1-r1)
  F-->>D: round 1 of 3, commits, who counts
  D->>C: the brief
  C-->>D: fixed or open, files, new findings
  D->>F: fr run resolve
  F-->>D: done, or the question at the limit
  D->>O: mark, or one more round
  O-->>D: the answer
  D->>F: the same command again
```

## Verification

strategy: candidate

Scenarios install the built fr and replay recorded sessions: a checked fix, an unrelated change, a
new finding during a check, the limit and both answers, a reissue with one open and one fixed
finding, a fresh, a resumed and a stale checker, a resumed agent offered as a whole review's reviewer,
and a run in progress from before this change.

## Test Plan

Nothing to walk: the candidate scenarios exercise every requirement on the installed build, and the operator chose no gate after the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-review-convergence--review-convergence | `derio-net/super-fr` | `2026-12-batch-review-convergence--review-convergence` | — |

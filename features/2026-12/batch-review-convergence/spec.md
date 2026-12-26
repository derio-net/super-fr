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
commit that was reviewed or checked. The *checked commit* is the last commit a fix check covered, or
the commit the review was issued over when there was none.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | While a review is held, the run may open a fix check for findings that review returned. It names the findings and covers the change from the checked commit to the current commit. The code must be committed. The review stays open: its ticket, its first reviewers and its evidence are kept. |
| R2 | A review resolves over changed code only when fix checks cover every change since it was issued, one after the other without a gap, and the last one covers the code as it stands. With no change it resolves as before. |
| R3 | A fix check counts only through the checker's own return, read by fr. The return names both commits, says for each named finding whether it is fixed or still open, and gives the files that belong to each. A journal entry or a record never stands in for it. Where fr cannot read the return, no fix check is accepted and the brief says so beforehand: changed code then needs a whole new review. |
| R4 | A change that belongs to no named finding voids the review. fr refuses when a changed file is given to no finding, or when the checker says that a change is unrelated, and names the files and the way forward: abandon and reissue. |
| R5 | The checker may raise new findings. They are recorded like the review's own, and one tagged `in` must be fixed and checked in a further round, or handled under R7. |
| R6 | A review has at most 3 rounds. A round is a fix check, or a whole new review issued because the code changed. The count belongs to the unit, so abandoning a review does not reset it. A reviewer that was lost while the code did not change costs no round. |
| R7 | When a round beyond the limit is asked for, or the review is resolved with `in` findings open after the last one, fr writes nothing, lists the open findings and asks the operator once per review: mark them as follow-ups, or allow one more round after which whatever is still open is marked. The answer is bound to a request id and checked in the session. Without a checked answer the review stays held. |
| R8 | Findings marked under R7 are recorded out of scope as the operator's decision. `deliver` accepts them without filing them first, the PR body lists them as known open defects, and close-out files each as an issue. They can be marked only while the code is the checked commit's. |
| R9 | A lens that a fix makes necessary is still owed: the lens set is computed again at the resolve, and a lens in it without a reviewer is refused as today. One fix check covers all lenses whose findings it names, and the checker is given the text of each of those lenses. |
| R10 | The agent that wrote the phase, and any phase executor, can never be a checker. |
| R11 | Every brief for a review or a fix check says, before the dispatch, who counts: a fresh agent, or also a resumed one on this harness. A whole review always needs a fresh agent. |
| R12 | A resumed agent counts for a fix check only when fr reads an answer it gave after that check was opened, and that answer names that check's commits. fr offers this only on a harness for which a real recorded resume is in the test fixtures. |
| R13 | The refusals tell four cases apart and say what to do in each: this session never dispatched that agent; it was dispatched before the review and gave no new answer; it answered, but about another commit; resuming cannot be read on this harness. |
| R14 | Finding ids are never used twice. Every review brief gives the next free number, counted over the journal and over what abandoned attempts of the unit returned. |
| R15 | When a held review is abandoned or issued again, the findings its reviewers returned are kept in the journal with the state they had. Nothing already recorded is changed. |
| R16 | A reissued review's brief lists the earlier findings of the unit and their states. The new reviewer must answer each one that is still open: fixed, or still there. A finding that is still there, or has come back, gets a new id that names the old one, and fr then counts the two as one finding with the newer one's state. fr refuses while an open earlier finding is unanswered. |
| R17 | The fr-goal and fr-debugging skills, the briefs, the refusals and the docs describe one and the same procedure. The sentence "Fixes are not re-reviewed" goes. |
| R18 | Runs that are in progress when fr is upgraded keep working, and a run that never opens a fix check behaves as before. |

## Design

### The fix check (R1, R2, R6)

`fr run fix-check <run-id> --step <id> [--item <unit>] --ticket <t> --revision <r> --fixes <ids>`
opens one. It takes the ticket and revision a claim takes, refuses uncommitted code, and refuses an
id that no reviewer of this review, nor an earlier fix check of it, returned. It appends a `Transition` to the held
attempt's ticket with the new event `fix-check`, whose `results` are `round`, `from`, `to`, `tree`,
`findings` and `opened`. The ticket stays the same and its revision moves, as after a claim. Then it
prints the checker's brief.

`Ticket.checked_tree` is the last fix check's `tree`, else `code_tree`, and `product_changed`
compares against it. So `authorize`, `decide`, the boundary check and the acceptance command agree
without a rule of their own. `authorize` keeps its refusal for any other change and now says which of
the two ways applies: open a fix check for a fix, abandon and reissue for anything else.

`fr.run.fix_check` holds the rules: `rounds_used` reads the unit's attempts since its last completed
one and counts fix checks plus abandoned attempts whose successor was issued over other code.
`MAX_ROUNDS = 3` is a constant, not a setting.

### What the checker returns (R3, R4, R5)

The brief carries the text to put into the checker's prompt word for word. The return ends with a
`fix-check` block, then a `review-findings` block for anything new:

````text
```fix-check
from: <commit>
to: <commit>
p1-r1 | fixed | src/a.py, tests/test_a.py
p1-r3 | open | src/b.py
unrelated: none
```
````

At the resolve fr takes each round's return and checks that the commits are the round's, that every
named finding has one line, that the files given cover exactly the code paths git reports between the
two commits, and that `unrelated` is `none`. A finding whose last answer is `open` cannot be recorded
as fixed. The checker of round *k* is named in the evidence as `fix_checkers`, `<round>=<agent id>`;
fr derives a `fix_checks` witness from the returns, as it does for `lenses`.

### Who counts (R10 to R13)

`ObservedSession` gains one question: the answers a given agent gave since a moment, each with its
time. OpenCode records a resume as a second dispatch of the same child, which fr already reads. On
Claude Code and omp the answer is in the child's own file. Support for each starts with a transcript
of a real resume captured into the fixtures; a harness without one says "fresh agent only" (R12).
Hermes cannot be read, so R3's last sentence applies there.

`verify_reviewer` keeps its rule for whole reviews. Its one refusal becomes R13's four, built in one
place that the fix check uses too. The implementer check is shared.

### At the limit (R7, R8)

This follows the over-budget question of `fr.run.leftovers`: a request id bound to the open findings
and the checked commit, two exact options (`Mark follow-ups <id>`, `One more round <id>`), and a
printed `fr journal add` line that records the answer in the spec journal, which no review holds as
an input. The shared part of that code moves to one helper; it is not copied. Where the session
cannot be read the answer is refused, because it closes findings, and the review stays held.

When the review resolves, fr itself writes the out-of-scope records for the marked findings, naming
the decision. `leftover_ids` already accepts an out-of-scope record that the operator answered.
`unaccounted` in `fr.record.pr_body` skips a finding named by such a decision, and the close-out files it
with its existing code. A code change after the last round must be checked or undone before anything can
be marked, and fr says so.

### Identity across a reissue (R14 to R16)

`review_findings_rule` for a phase says "continue after the highest", as the lens, spec and debug rules
do, and each rule is given the actual next number. Abandoning a review (`claim --abandoned`,
`advance --redispatch`) first reads the returns of that attempt's reviewers and its draft step record
and adds the findings to the journal in the same commit. The next ticket is issued over that journal.

A finding entry gets an optional `same-as=<id>`. In a return it is written at the end of the summary:
`p1-r5 | in | the token is still logged (same as p1-r2)`. `effective_finding_states` gives the older
one the state of the newer, so gates, handoffs and the PR body count one finding. The link must name
an earlier finding of the same journal. An earlier open finding that is now fixed is
answered in a `prior-findings` block: `<id> | fixed | <evidence>`.

### Stored shapes (R18)

| Kind | Version | Why |
|---|---|---|
| `run` | 14 to 15 | the `fix-check` transition |
| `journal` | 6 to 7 | `same-as` on a finding |
| `record` | 14 to 15 | `same_as` on a finding item, `fix_checkers` evidence |

Each hop only moves the stamp, because no stored value changes its meaning. The shapes before it are
frozen where the repo's rule on artifact versions asks for that. No workflow manifest gets a new
step, so no run in progress has to be reshaped.

### Words (R17)

`SKILL.md` of fr-goal, sections 6 and 7a, and of fr-debugging describe the fix check, the limit and
who counts. The batch `goal-guidance` edits the first file too, so the change there stays within
those two sections. The mirrors come from the sync scripts.

## Design shape

```diff
  packages/fr/src/fr/
    run/
+     fix_check.py          # rounds, the limit, the checker's brief and block
+     operator_request.py   # one request id, two options, one checked answer
      model.py              # Ticket.checked_tree, the fix-check transition
      returns.py            # authorize: a checked fix passes, other changes void
      review_return.py      # next free id, same-as, prior-findings
      leftovers.py          # its question now uses operator_request.py
      observed.py           # answers an agent gave since a moment
      evidence/review.py    # who counts, and the four refusals
      evidence/lenses.py    # ids and prior findings of a lens review
    journal/model.py        # same-as, folded into the finding's state
    record/pr_body.py       # known open defects the operator marked
    commands/run_cmd.py     # fr run fix-check, findings kept on abandon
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
  F-->>D: done, or what is still owed
  D->>F: a round beyond the limit
  F-->>O: open findings, mark or one more round
```

## Verification

strategy: candidate

Scenarios install the built fr and replay recorded sessions: a checked fix, an unrelated change, a
new finding during a check, the limit and both answers, a reissue with one open and one fixed
finding, and a fresh, a resumed and a stale checker.

## Test Plan

Nothing to walk: the candidate scenarios exercise every requirement on the installed build, and the operator chose no gate after the merge.

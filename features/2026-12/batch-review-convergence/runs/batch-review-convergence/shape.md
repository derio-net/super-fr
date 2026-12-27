A review stays open while its findings are fixed. An independent agent reads each fix alone, and
only what it returns lets the review resolve over the changed code.

```text
fr run fix-check --fixes p1-r1      # opens a round: last checked commit -> HEAD
  a checker reads the brief, answers with a `fix-check` block
rounds.classify(every answer, every session of the review)
  unanswered, malformed    not counted; newer code replaces the round
  void                     not counted; an unrelated change: take it back, or reissue the review
  unclear                  not counted; "unrelated" in words fr cannot match: that checker
                           corrects it, or take the change back, or reissue the review
  differing, unreadable    counted; nothing is taken as checked
  answered                 counted; the checked commit moves
fr run resolve              # passes only if the last answered round ends at the code as it stands
after 3 rounds              # Mark follow-ups <id> | One more round <id>, asked once
```

```diff
  packages/fr/src/fr/
    run/
+     fix_check.py          # opens and settles a round, writes it into the ticket
+     rounds.py             # the one classification of a round, and what each state allows
+     checkers.py           # what reviewers and checkers answered, over all sessions
+     check_block.py        # parses the checker's block
+     review_limit.py       # the limit, the operator's question, the marking
+     review_lineage.py     # ids never reused; findings kept when a review is reissued
+     read_only_calls.py    # may a resumed agent have written the fix?
      model.py, tickets.py, returns.py   # the checked commit; the limit before a reissue
      observed.py, omp_store.py          # each answer an agent gave; a child after a restart
      evidence/review.py, lenses.py      # who counts; the findings each review owes
    journal/model.py        # `same-as`: a finding that came back is one finding
    record/pr_body.py       # known open defects the operator marked
    triage/cursor.py        # the queue judges a debug fix by its checked code
    artifacts/registry.py   # run 15, journal 7, record 15: stamps only
  plugins/super-fr/skills/  # fr-goal and fr-debugging: one procedure
  tests/scenarios/review-*.sh   # seven walks of the installed fr
```

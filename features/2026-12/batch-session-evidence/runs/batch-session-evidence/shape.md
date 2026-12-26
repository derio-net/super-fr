An operator's answer passes one reader. It refuses a moved store, and each caller turns that into
its own refusal. A claim that closes something also needs a session fr can read.

```text
answered_rounds_since(env, since, store=None)      # fr/run/telemetry.py
  a store variable is set, no store given  ->  MovedStoreError
    gate_provenance                 RunRefusal; not read under --no-questions
    derive_gate_answer              let through; record/apply.py refuses the record
    verify_operator_answer          OperatorClaimRefusedError
    git_policy/ask._verify_answer   AskRefusedError
    leftovers._recorded_choice      refused, Grow as well as Hand off
    gate_degradation_notice         only prints
  the session cannot be read  ->  None
    verify_operator_answer(binding=True)    refused: a resolution, a narrowing, a lowered exit
    verify_operator_answer(binding=False)   recorded, with a note in the entry's body
```

```diff
  packages/fr/src/fr/
    run/telemetry.py             # the one reader of an operator's answer
+     MovedStoreError, moved_store, moves_the_store
    run/observed.py              # observed_session gains `store`; hints for `questions`
    run/omp_store.py             # sessions_dir and find_session_file, given a store
    journal/operator.py          # which claims bind, and the way forward for each case
    journal/leftovers.py
+     exit_record_id             # ids only fr itself writes
    journal/model.py             # indents a pasted journal header, so it stays text
+     runs_own_finding           # one rule for a leftover and for what a refusal advises
    run/leftovers.py            # a refused choice prints a command with a free id
    record/apply.py              # refuses, or notes an unverified decision
    run/evidence/suite_end.py    # a log must show a pass, or end in exit=0
+     _passes, _failed, _verdict, _shown
  tests/
    conftest.py                  # removes the store variables instead of setting two
+   unit/session_store.py        # sessions at the harness's own place under the test HOME
+   unit/test_moved_store.py, unit/test_unread_operator_claim.py
+   scenarios/session-evidence.sh
  docs/explainers/01-fr-goal.md  # "What a session can prove"
```

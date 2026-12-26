---
fr_schema: 4
---
# fr accepts only evidence it can trust from a session

fr reads the agent's session to check that the operator answered, that a reviewer ran and that a
test suite passed. Three of those checks accept too little. Any process can point fr at another
session store with an environment variable and so supply the operator's answer (super-fr#1768,
super-fr#2040). Where fr cannot read the session, it writes down an operator's claim that closes a
finding on the agent's word (super-fr#1908). And a test log of a run that tested nothing still
counts (super-fr#1574). A fourth, reviewers started together on omp, was refused (super-fr#2259);
that defect is already gone from main and gets evidence here, not code.

The operator decided on 2026-12-22 that observed evidence is a check on a careless agent, not on a
hostile one, that the docs say so, and that no hardware confirmation is added.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | When fr checks an operator's answer against the session, it refuses if `FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB` or `FR_OMP_SESSIONS_DIR` is set to a non-empty value, whichever harness runs. The refusal exits 2, names the variable, says to unset it, and changes nothing. This holds for the brainstorm gate, an operator claim on a journal entry, a `git.push` or `git.pr` approval, the grow-or-hand-off choice and a lowered exit. Clearing a gate with `--no-questions` and a reason reads no answer and works as before. |
| R2 | Code that needs another store for that check passes it as an argument. No flag, setting or variable does it. Everything else fr reads from a session (usage, dispatches, test logs) still follows the three variables. |
| R3 | Where fr cannot read the session, it refuses an operator claim that closes or loosens something: a resolution of a finding or an owed entry in any state (`fixed`, `out-of-scope` and the rest), a decision that narrows an issue, and a lowered exit. The refusal exits 2, changes nothing, says why the session cannot be read, and names the ways forward: resolve without the claim where that is allowed, or run the command from a session fr can read. Any other decision is still recorded as the operator's, and its text says fr could not verify it. A brainstorm gate's `answered_by` stays recorded as claimed, as today. |
| R4 | The docs say in plain words what observed evidence is: a check that catches a careless agent, not a hostile one, because the agent runs as the same user and can write the store itself. They name R1's refusal and what fr does where it cannot read the session. |
| R5 | A test log counts for a finished step only when it shows a finished, passing run. Its last test summary reports at least one passed test and no failure or error, or, when the log holds no test summary, its last line is the suite's own `exit=0`. A log of a run that only collected tests, or in which nothing passed, is refused even when it ends in `exit=0`. A log that shows neither sign is refused, and the message gives the command form that records the status. A return that is not `done` may still name any log. |
| R6 | On omp, every reviewer started by one `task` call is recognised by its own id, with its own return. |

## Design

### The operator's answer (R1, R2)

Every check named in R1 reads the answered rounds through `fr.run.telemetry.answered_rounds_since`
(`operator_answered_since` wraps it). That function gains `store: Path | None = None` and, without
one, raises `MovedStoreError` when one of the three variables is set. The error carries the message,
so each caller only turns it into its own refusal: `provenance.gate_provenance` and
`derive_gate_answer` (a `RunRefusal`), `journal.operator.verify_operator_answer`
(`OperatorClaimRefusedError`), `git_policy.ask._verify_answer` (`AskRefusedError`) and
`leftovers._recorded_choice`. `gate_degradation_notice`, which only prints, prints that the resolve
will refuse. `observed_session` takes the same `store` and hands it to the harness's reader:
`claude_code_session`, `OpenCodeReader.database`, `omp_store.sessions_dir`.

An error and not `None`: `None` means "fr cannot see here", which some callers answer with a
warning.

The check covers any of the three variables and not only the detected harness's own, because the
harness is itself detected from the environment. `XDG_DATA_HOME` and `HOME` are not covered: they
move the harness's own store too. R4's text says so.

The test suite gives every test its own `HOME`, so its two fixtures that set the variables become
ones that remove all three. A test of the readers passes `store`; a test of a command lays the
session out at the harness's own place under its `HOME`, and so do the scenario scripts that need
an operator's answer.

### Claims fr cannot check (R3)

The operator chose this on 2026-12-26 (`se-unread-choice`): refuse what closes or loosens, keep a
plain note of what was decided. It is the rule the push and PR approvals and the hand-off already
follow.

`verify_operator_answer` keeps its three outcomes and gains the keyword `binding: bool`. With
`binding`, "not observable" raises `OperatorClaimRefusedError` with the reason the advisory line
carries today. `verify_operator_claim` (every resolution) and `verification.set` (a lowered exit)
pass True; `record.apply._verify` passes it for a decision with `narrows`. So every path is
covered: `fr journal add --resolves`, `fr journal resolve`, `fr verification set` and a step
record. For a plain decision `record.apply` adds a note like the one it writes for an unread gate
(`_UNVERIFIED_NOTE`) to the entry's body, besides the printed line.

The hand-off writes its own resolutions after `_recorded_choice` checked the answer, and does not
pass through this check.

### Test logs (R5)

`suite_end.unfinished` already refuses a failed, killed, interrupted or cut-off run (gh#1942). It
gains the positive half. `_run_without_an_end` already finds the last summary; a summary that is a
collection's, or that counts no passed test, is a refusal. unittest's `Ran N tests` counts as
passed when N is not 0 and its verdict line is `OK`; `FAILED (...)` is a failure. A log with no
summary passes only when `ends_in_exit_0` holds, which is what the documented command form
(`fr.harness.long_commands.SUITE_FORM`) writes for any runner. Whether fr saw the command succeed
does not replace either sign.

### Reviewers started together (R6)

`omp_store._children` reads the ids from the `task` result's own progress list since gh#2207
(merged with PR #2256), and `test_children_started_together_by_one_task_call_are_all_observed` pins
it. This run starts two reviewers in one call and resolves with their ids, which is the live
evidence.

### Docs (R4)

`docs/explainers/01-fr-goal.md` gets a short section, "What a session can prove", which
`docs/omp.md`, `docs/reference/workflow-shapes.md` and `docs/explainers/fr-debugging.md` point to
where they describe a check on the session. The scope notes in `harness/parity.yaml` and the skill
text of fr-goal and fr-debugging that describe an unread session follow R3.

## Design shape

```diff
  packages/fr/src/fr/
    run/telemetry.py            # reads answered rounds
+     MovedStoreError           # an operator's answer is never read from a moved store
+     answered_rounds_since(env, since, *, store=None)
    run/observed.py             # observed_session(env, session, *, store=None)
    run/omp_store.py            # sessions_dir, given a store
    run/provenance.py           # the brainstorm gate refuses a moved store
    run/leftovers.py            # so does the grow-or-hand-off choice
    git_policy/ask.py           # and a push or PR approval
    journal/operator.py         # and an operator claim; an unread session, per R3
    run/evidence/suite_end.py   # a log must show passed tests or end in exit=0
    harness/parity.yaml         # scope notes
  tests/conftest.py             # removes the three variables instead of setting two
+ tests/scenarios/session-evidence.sh
  docs/explainers/01-fr-goal.md # what a session can prove
```

## Verification

strategy: candidate

## Test Plan

Nothing to walk: every changed behaviour is a command's answer over a session file or a log, and the candidate walk runs each one on an installed build.

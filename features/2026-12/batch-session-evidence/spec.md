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
| R1 | When fr checks an operator's answer against the session, it refuses if `FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB` or `FR_OMP_SESSIONS_DIR` is set to a non-empty value, whichever harness runs. The refusal exits 2, names the variable, says to unset it, and changes nothing. This holds for the brainstorm gate, an operator claim on a journal entry, a `git.push` or `git.pr` approval, the grow-or-hand-off choice and a lowered exit. Clearing a gate with `--no-questions` and a reason reads no answer and works with the variables set. |
| R2 | Code that needs another store for that check passes it as an argument. No flag, setting or variable does it. Everything else fr reads from a session (usage, dispatches, test logs) still follows the three variables. |
| R3 | Where fr cannot read the session, it refuses an operator claim that closes or loosens something: a resolution of a finding or an owed entry in any state (`fixed`, `out-of-scope` and the rest), a decision that narrows an issue, and a lowered exit. The refusal exits 2, changes nothing and says why the session cannot be read. Any other decision is still recorded as the operator's, and its text says fr could not verify it. A brainstorm gate's `answered_by` stays recorded as claimed, as today. |
| R3a | A message that offers a command with `--answered-by operator` says that it needs a session fr can read, and names a way forward that does not. R3's own refusal does the same. No message about an operator's answer tells the reader to set one of R1's variables. |
| R4 | The docs say in plain words what observed evidence is: a check that catches a careless agent, not a hostile one, because the agent runs as the same user and can write the store itself. They name R1's refusal, what fr does where it cannot read the session, and which variables of the harness itself still move the store. |
| R5 | A test log counts for a finished step only when it shows a finished, passing run. Its last pytest or unittest summary reports at least one passed test, and no run in the log failed. A pytest or unittest summary of a run that only collected tests, or in which nothing passed, is refused even when the log ends in `exit=0`. A log with no such summary counts only when its last line is the suite's own `exit=0`; that line is all fr can judge for another runner. A log that shows neither is refused, and the message gives the command form that records the status. A return that is not `done` may still name any log. |
| R6 | On omp, every reviewer started by one `task` call is recognised by its own id, with its own return. |

## Design

### The operator's answer (R1, R2)

Every check named in R1 reads the answered rounds through `fr.run.telemetry.answered_rounds_since`
(`operator_answered_since` wraps it). That function gains `store: Path | None = None` and, without
one, raises `MovedStoreError` when one of the three variables is set. The error carries the message,
so each caller only turns it into its own refusal:

- `provenance.gate_provenance`: a `RunRefusal`. It reads the rounds only when `no_questions` is
  false; today it reads them first.
- `provenance.derive_gate_answer`: lets the error through, and `record.apply` turns it into a
  `RecordRefusedError`, the only refusal its callers print.
- `journal.operator.verify_operator_answer`: `OperatorClaimRefusedError`.
- `git_policy.ask._verify_answer`: `AskRefusedError`.
- `leftovers._recorded_choice`: its own refusal, for `Grow` as well as `Hand off`.
- `provenance.gate_degradation_notice` only prints: it says that the resolve will refuse.

`observed_session` takes the same `store` and hands it to the harness's reader:
`claude_code_session`, `OpenCodeReader.database`, `omp_store.find_session_file` and
`omp_store.sessions_dir`.

An error and not `None`: `None` means "fr cannot see here", which some callers answer with a
warning.

The check covers any of the three variables and not only the detected harness's own, because the
harness is itself detected from the environment. `HOME` and OpenCode's own `XDG_DATA_HOME` are not
covered: they move the harness's store and fr's reading of it together. fr does not follow Claude
Code's `CLAUDE_CONFIG_DIR` today and will not start: it would be one more variable that supplies an
answer. An operator who uses it links `~/.claude/projects` to the moved directory. R4's text says
all three.

The test suite gives every test its own `HOME`, so `conftest`'s two fixtures that set the variables
become one that removes all three, and `fixture_templates.build_paths` stops setting them. A test of
the readers passes `store`. A test of a command, `omp_fixture` and `opencode_fixture` lay the
session out at the harness's own place under the test's `HOME`, and so do the scenario scripts that
need an operator's answer (`_ask_approve.sh` and those that call the reader).

### Claims fr cannot check (R3, R3a)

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

The refusal says: fix the finding or, for one already filed out of scope and then fixed, file the
fix as its own finding; or run the command from a session fr can read. Three messages that offer
the claim today get the same half-sentence: `journal/leftovers.py` (let a leftover stand),
`run/evidence/journals.py` (an unauthorized fix) and `run/deliver.py` (a lowered exit).
`observed.why_unobservable` names the `FR_` variables for every kind of evidence; for `questions` it
names the harness's own place instead.

### Test logs (R5)

`suite_end.unfinished` already refuses a failed, killed, interrupted or cut-off run (gh#1942). It
gains the positive half, over the marks it already walks:

- **pytest.** The last summary must count at least one `passed`. A `collected` or `no tests ran`
  summary, or one of only skipped, deselected or xfailed tests, does not.
- **unittest.** The verdict is the first non-blank line after `Ran N tests`. `OK` or `OK (...)`
  passes when N minus the skipped ones is not 0. `FAILED (...)` is a failure. With any other
  verdict (Twisted's `PASSED (...)`) the line is no summary, and the log needs `exit=0`.
- **An earlier failure.** A summary that counts a failure is refused wherever it stands, not only
  last, and so is a `FAILURES` or `ERRORS` heading. Neither counts inside a report section, where a
  captured test may quote a whole pytest log.
- **No summary.** Only `ends_in_exit_0` passes, which is what the documented command form
  (`fr.harness.long_commands.SUITE_FORM`) writes for any runner. Whether fr saw the command succeed
  does not replace it. An empty run of another runner (`go test` with no test files) and
  `pytest --co -qq`, which prints no summary, are not seen; the docstring says so.

### Reviewers started together (R6)

`omp_store._children` reads the ids from the `task` result's own progress list since gh#2207, and
`test_children_started_together_by_one_task_call_are_all_observed` pins it. A script cannot start
omp reviewers, so the live evidence is this run's own lens review: its reviewers are started in one
call, and the resolve that names their ids is accepted. The row records it.

### Docs (R4)

`docs/explainers/01-fr-goal.md` gets a short section, "What a session can prove", which
`docs/omp.md`, `docs/reference/workflow-shapes.md` and `docs/explainers/fr-debugging.md` point to
where they describe a check on the session. The scope notes in `harness/parity.yaml` and the skill
text of fr-goal and fr-debugging that describe an unread session follow R3.

## Design shape

```diff
  packages/fr/src/fr/
    run/telemetry.py               # reads answered rounds; answered_rounds_since gains `store`
+     MovedStoreError              # an operator's answer is never read from a moved store
    run/observed.py                # observed_session gains `store`; hints for `questions`
    run/omp_store.py               # sessions_dir and find_session_file, given a store
    run/provenance.py              # the brainstorm gate refuses a moved store
    run/leftovers.py               # so does the grow-or-hand-off choice
    git_policy/ask.py              # and a push or PR approval
    journal/operator.py            # and an operator claim; `binding` refuses an unread session
    record/apply.py                # says which claims bind; notes an unverified decision
    verification/set.py            # a lowered exit binds
    journal/leftovers.py           # } messages that offer an operator claim
    run/evidence/journals.py       # }
    run/deliver.py                 # }
    run/evidence/suite_end.py      # a log must show passed tests, or end in exit=0
    harness/parity.yaml            # scope notes
  plugins/super-fr/skills/         # fr-goal, fr-debugging: an unread session
  tests/conftest.py                # removes the three variables instead of setting two
  tests/unit/fixture_templates.py  # and the template builds
+ tests/scenarios/session-evidence.sh
  tests/scenarios/_ask_approve.sh  # the approval sits in the scenario's HOME
  docs/explainers/01-fr-goal.md    # what a session can prove; three pages point to it
```

## Verification

strategy: candidate
- omp-reviewers-started-together: none — a script cannot start omp reviewers; the unit test named in the row pins the reader, and this run's lens review is dispatched as one call and accepted.

## Test Plan

Nothing to walk: the candidate walk runs the other three rows on an installed build before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-session-evidence--session-evidence | `derio-net/super-fr` | `2026-12-batch-session-evidence--session-evidence` | — |

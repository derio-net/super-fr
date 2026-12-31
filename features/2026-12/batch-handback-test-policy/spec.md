---
fr_schema: 4
---
# Recovery briefs follow the repo's test policy

## Background

When the wave driver hands a pull request back to its session, the brief says "Run the test
suite", whatever the repo declares (super-fr#2391). In wave 40 a worker resolved a two-line
conflict and then started the full local suite on a loaded host, in a repo whose `.fr/ci.yaml`
declares `tests: ci` and a bounded `fast_tier`.

What the code does today:

- `conflict_brief` and `carry_brief` (`packages/fr/src/fr/triage/queue_handback.py`) hold that
  sentence. A reissue, an early conflict (`_probe_conflict`) and a fresh conflict session
  (`_fresh_conflict`, `wave_driver_recovery.py`) all send `conflict_brief`.
- `red_brief` (`batch_dispatch.py`) asks for no tests.
- `MERGE_TARGET_SENTENCE` (`packages/fr/src/fr/settle/managed.py`) ends every driver brief. When
  `deliver` refuses a proof because the base moved, it says to give a full-suite log first.
- Phase and `deliver` briefs already follow the policy: `tests_brief`
  (`packages/fr/src/fr/run/brief.py`) reads `declared_tests_mode` and `declared_fast_tier`
  (`packages/fr/src/fr/run/ci_evidence.py`), fills `{base}` with the default ref, and refuses a
  policy it cannot read or a base git cannot name.

## Requirements

| ID | Requirement |
|---|---|
| R1 | The conflict brief (queue ejection, reissue, early conflict and fresh conflict session), the carry brief and the red-CI brief follow the test policy of the repo that the pull request belongs to. They read it through the same function as the phase and `deliver` briefs. There is no second reader, and fr's code holds no test command of any repo. |
| R2 | Under `tests: ci` with a `fast_tier`, these briefs tell the worker to run the tests that cover what it changed or resolved and then, last, the fast tier, printed as one command with `{base}` filled in as in a phase brief. |
| R3 | Under `tests: ci` without a `fast_tier`, they ask for the covering tests only, and say that the repo names no fast tier and that nothing broader is to be run. |
| R4 | Under `tests: ci` they also say that these checks are advisory and prove neither delivery nor landing, that CI on the pushed head is the full-suite evidence, and that the full suite is not to be run locally, except in the one case that the shared sentence of R7 names. |
| R5 | In a repo that does not declare `tests: ci`, or whose declaration fr ignores because the configuration branch is not protected, the text of all briefs stays as it is today. |
| R6 | When the policy cannot be read, or the fast tier needs a base that git cannot name, the driver sends no brief and records no hand-back. It gives the reason once per head and reason, tries again on a later pass, and does not count the held hand-back as work done. The hand-back budget is not used, and one repo's unread policy does not stop another repo's hand-backs. |
| R7 | Under `tests: ci` the shared sentence at the end of these briefs names a newer pull-request run that reports the new base as the proof after the base moved. It names a local full-suite log only for the case that the forge keeps reporting the old base. |
| R8 | Nothing else changes: the merge target, the push and force-push rules, the review renewal of a debug batch, the approval line, the hand-back budgets, the queue's gates, and what `deliver` and the queue accept as evidence. |
| R9 | The wave driver's page says which checks a handed-back worker is asked to run, and what happens when the policy cannot be read. |

### Not in this change

- The dispatch brief, which starts a normal run: the run's own phase and `deliver` briefs carry
  the policy. It keeps the shared sentence as it is; the operator's answer on that sentence was
  about recovery briefs. Both versions name the same two proofs that `deliver` accepts, in a
  different order, so neither is wrong, and a later recovery brief gives the order to follow.
- The archive-conflict brief. It serves only archive pull requests of an older fr and asks for no
  tests.
- CI shards (super-fr#2354) and compute admission (super-fr#2366).

## Design

**One reader.** `fr.run.ci_evidence` gets `SuitePolicy(mode, fast_tier)` and
`suite_policy(repo_root) -> SuitePolicy | None`: today's body of `tests_brief` without its
printing. It returns None when the repo does not declare `tests: ci`, substitutes `{base}` with
`fr.git.remote_default_ref`, and joins the command to one line. It raises `CiEvidenceRefused` for
an unreadable policy and its subclass `FastTierBaseError`, which holds git's reason, for a base git
cannot name. `tests_brief` calls it and turns both into the refusals it prints now, word for word.

`{base}` stays the default ref also when a brief merges a queue slot's commit: the documented
meaning of the placeholder is the run's default ref, and the tier's own bounds limit the extra
files of the entries ahead.

**The words.** A new module, `fr.triage.recovery_tests`, holds the wording and is pure. From a
`SuitePolicy | None` it gives the check step for a merge, the check line for a red pull request
(none without a policy), and the shared sentence. `fr.settle.managed` keeps
`MERGE_TARGET_SENTENCE` and adds `MERGE_TARGET_CI_SENTENCE` beside it; both start with the same
text about named blockers. The three briefs take a required `tests: SuitePolicy | None`, so no
caller can leave the policy out unnoticed. `batch_dispatch.py` is at 995 of its 1,000 lines, so
`red_brief` moves to `queue_handback.py` beside the other two, and `batch_dispatch` re-exports it
as it does `conflict_brief`.

**The driver.** `RecoveryMixin` gets `_suite_policy(repo)`, which reads the policy at
`self.checkout(repo).path` and turns a refusal into `PolicyUnreadError` (in
`fr.triage.recovery_tests`). `_hand_back`, `_probe_conflict`, `_red_hand_back` and
`carry_hand_back` read it only when they are about to build a brief, before any message or event.

The error is caught where each path reports, because the paths account for a pass differently:

| Path | Caught in | What the pass says |
|---|---|---|
| early conflict | `_probe_conflict` | the reason once (`_probe_said`); not acted |
| red CI | `_red_hand_back` | the reason once (`_said_once`); not acted |
| owed hand-back of an ejection | `_eject_handback` | the reason once (`_once`); not acted |
| the ejection itself | `QueueExecutor._eject` | `ejected; its hand-back is held`, without the reason: the owed hand-back is tried on the next pass and gives it, so it is said once; the ejection is work |
| reissue and carry | `QueueExecutor.execute` | one line with the reason, once per head and reason through `QueuePorts.warned`; the line is in `quiet`, so the pass has not acted |

The planner plans a reissue or a carry again while no conflict event is recorded, so each of these
is retried. The hold never reads as "handed to the red recovery", the words for an empty red line.

The batch engine serves only repos on the quiet and stealth placements, where the policy comes
from the protected configuration branch, so the branch that the driver's clone has checked out
never decides it.

**The scenario.** It is written first, before any code of this change, and is seen to fail on the
brief's text. Its world:

- The forge serves the rules of `fr-config` as protected and leaves commit checks to the base fake
  of `merge-train-label-gate`, whose `red` list makes a head red. The fake of
  `queue-delivery-evidence` answers every commit as green, so only its `fr-config` rules are reused.
- `ci.yaml` on `fr-config` names `gate_checks` with the check that the `red` list fails, because
  `tests: ci` is refused without valid gate checks.
- Each phase has its own budget: a new dispatch event (or a new batch) and a new head, because a
  dispatch allows two hand-backs of each kind and a head gets one. So a missing message in the
  unread phase comes from the policy and not from a spent budget.

## Design shape

```text
.fr/ci.yaml (protected configuration branch of the PR's repo)
      |
fr.run.ci_evidence.suite_policy            <- the one reader
      |-- fr.run.brief.tests_brief         phase and deliver briefs (same output as before)
      `-- wave driver, per repo
            |-- unread --> nothing sent, nothing recorded, reason once, retry
            `-- SuitePolicy | None --> fr.triage.recovery_tests (words)
                  |-- conflict_brief   eject, reissue, early conflict, fresh session
                  |-- carry_brief
                  `-- red_brief

packages/fr/src/fr/
  run/ci_evidence.py               + SuitePolicy, FastTierBaseError, suite_policy
  run/brief.py                     ~ tests_brief calls suite_policy
  settle/managed.py                + MERGE_TARGET_CI_SENTENCE
  triage/recovery_tests.py         + the wording, PolicyUnreadError
  triage/queue_handback.py         ~ conflict_brief, carry_brief, red_brief (moved here) take tests=
  triage/batch_dispatch.py         ~ re-exports red_brief
  triage/wave_driver_recovery.py   ~ read the policy, hold when unread
  triage/operator_entries.py       ~ carry_hand_back does the same
  triage/wave_driver_execute.py    ~ _eject_handback: a held hand-back stays owed
  triage/queue_exec.py             ~ a held eject, reissue or carry; quiet, not acted
docs/explainers/fr-wave-driver.md  ~ what a handed-back worker runs
tests/scenarios/handback-test-policy.sh  + the installed driver against a fake forge
```

## Verification

strategy: candidate
gate: reviewer

The scenario runs the installed driver against a fake forge, a fake session and disposable
repositories, and reads the text that the session receives. The Design describes its world.

## Test Plan

Nothing to walk: the candidate scenario reads the briefs that the installed driver sends, and no part of the change needs a deployed service.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-handback-test-policy--handback-tests | `derio-net/super-fr` | `2026-12-batch-handback-test-policy--handback-tests` | — |

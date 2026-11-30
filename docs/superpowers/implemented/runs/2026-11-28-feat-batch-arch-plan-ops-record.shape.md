# Shape of the change — as delivered

```text
packages/fr/src/fr/
  plan_ops.py                 - tick(), complete_phase() and their section (−86)
  record/apply.py             ~ _check_plan_parses docstring no longer names plan_ops.tick

tests/
  plan_state.py               + tick(), complete_phase() → StepRecord → apply_record → ApplyOutcome
  unit/test_tripwire_plan_ops_tick_retired.py
                              + ast walk of packages/ + tests/: imports (absolute and relative),
                                fr.plan_ops.<name> chains, any rebinding in plan_ops.py;
                                planted self-tests + a no-false-positive test
  unit/test_plan_ops.py       ~ byte-identity tests on the helper
                              + scratch-parse refusal leaves every phase file byte-identical (R6)
                              + refactor-gate refusal leaves every phase file byte-identical (R6)
  unit/test_v2_plan_ops.py    ~ behaviour tests on the engine's errors and wording;
                              - test_tick_unknown_step_id (pinned by test_record_apply "unknown tick id")
  unit/test_plan_ops_split.py ~ tick/complete_phase out of the kept-writers list (R9)
  unit/test_journal_cmd.py, unit/test_run_cli.py, unit/test_run_idle.py,
  integration/test_v2_full_lifecycle.py
                              ~ import from tests.plan_state

.changes/feat-batch-arch-plan-ops-record.yaml        + bump: patch
docs/acceptance/features/2026-11-28-retire-plan-ops-tick.yaml
                              + plan-state-written-by-record-engine (ci)

before:  test ──► plan_ops.tick ──► write ──► re-parse ──► stage
after:   test ──► plan_state.tick ──► StepRecord ──► apply_record
                                         overlay ─► refactor gate ─► scratch parse ─► write ─► commit
```

<!-- fr:journal-schema=4 -->
# Journal: 2026-11-28-retire-plan-ops-tick

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-28T17:53:04+00:00 input=true -->
### operator-brief · discovery · Batch arch-plan-ops-record: super-fr#1522, retire plan_ops.tick and complete_phase onto the record engine

Batch `arch-plan-ops-record` of derio-net/super-fr, one issue, one PR.

#1522 — Retire plan_ops.tick and complete_phase onto the record engine (behaviour change, needs a spec).
Costly-part design (d) from the #1318 review (section 6.4). plan_ops.tick and
plan_ops.complete_phase have no caller under packages/: `fr plan edit --tick` goes
through the record engine, and every other plan_ops importer uses other names. Tests
import tick 18 times and complete_phase 15 times. Not a refactor: the record engine
builds ticks in an overlay, parses a scratch copy before any byte lands and applies
the refactor gate; plan_ops writes first and re-parses after. The spec must state
which test imports change their expectations and why; whether the functions are
deleted or kept as thin wrappers; the preserved refusals (unknown step, unticked
steps, manual-phase note). Guard: once retired, a tripwire that nothing under
packages/ or tests/ imports them.

<!-- fr:journal kind=decision scope=spec id=d-fate created=2026-11-28T17:53:04+00:00 decided_by=operator -->
### d-fate · decision · Delete plan_ops.tick and complete_phase outright

Operator chose delete (recommended) over thin engine wrappers or a deprecation release. A tripwire bans the names from packages/ and tests/. decider: operator.

<!-- fr:journal kind=decision scope=spec id=d-test-setup created=2026-11-28T17:53:04+00:00 decided_by=operator -->
### d-test-setup · decision · Setup-only tests use one shared engine helper, tests/plan_state.py

Operator chose a shared helper that builds a StepRecord and calls apply_record (recommended) over CliRunner calls to fr plan edit or direct YAML writes. Fixtures the refactor gate refuses are fixed, never bypassed. decider: operator.

<!-- fr:journal kind=decision scope=spec id=d-behaviour-tests created=2026-11-28T17:53:04+00:00 decided_by=operator -->
### d-behaviour-tests · decision · Behaviour tests are re-pointed onto the engine, duplicates dropped

Operator chose re-pointing each refusal/property test onto the engine with the engine's error type and wording (recommended), dropping one an existing engine test already pins, plus a new byte-identical-on-refusal test. decider: operator.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-28T17:53:04+00:00 decided_by=operator -->
### d-verification · decision · Verification strategy none (CI suite), gate developer, one acceptance row

Operator chose CI-only verification with one acceptance row (recommended): no candidate walk, no Test Plan. decider: operator.

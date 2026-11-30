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

<!-- fr:journal kind=finding scope=spec id=sr-r1-1 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-1 · finding [open] (reviewer: in scope) · A test the spec never mentions pins tick/complete_phase as plan_ops writers, and a live spec's R9 requires they stay importable

tests/unit/test_plan_ops_split.py:118-135 parametrizes test_plan_ops_keeps_its_writers over both names; docs/superpowers/specs/2026-11-27-plan-ops-split-design.md R9 lists them as staying importable.

<!-- fr:journal kind=finding scope=spec id=sr-r1-2 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-2 · finding [open] (reviewer: in scope) · The acceptance row falls under strategy: none with no per-row reason, which fr refuses

verification/rows.py:361-366 needs a per-row reason for a none row.

<!-- fr:journal kind=finding scope=spec id=sr-r1-3 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-3 · finding [open] (reviewer: in scope) · No change fragment, although the PR removes public functions from packages/fr/src

AGENTS.md release rules: packages/*/src changes need a fragment.

<!-- fr:journal kind=finding scope=spec id=sr-r1-4 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-4 · finding [open] (reviewer: in scope) · The spec misstates what commit_records does outside a git repo and whether it raises

records_commit.py:90-98: silent no-op outside git; re-raises quiet/stealth push errors.

<!-- fr:journal kind=finding scope=spec id=sr-r1-5 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-5 · finding [open] (reviewer: in scope) · Fixtures in four files sit in git repos, but the spec names only test_journal_cmd as committing

test_run_cli.py _repo, test_run_idle.py _repo, tests/integration/conftest.py tmp_repo are git-backed.

<!-- fr:journal kind=finding scope=spec id=sr-r1-6 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-6 · finding [open] (reviewer: in scope) · The R6 test does not prove the write-order change unless it uses a refusal the old path raised after writing

plan_ops.py refusals fire before write_text_atomic; only the post-write re-parse could leave a written file.

<!-- fr:journal kind=finding scope=spec id=sr-r1-7 created=2026-11-28T17:58:46+00:00 state=open review_scope=in -->
### sr-r1-7 · finding [open] (reviewer: in scope) · Minor line-reference drift in the Which tests change table

test_v2_plan_ops.py:716, test_plan_ops.py:604.

<!-- fr:journal kind=review scope=spec id=spec-review-r1 created=2026-11-28T17:58:46+00:00 -->
### spec-review-r1 · review · independent spec review: 7 findings

Findings sr-r1-1 … sr-r1-7, all in scope, all fixed in the spec. Decisions d-fate, d-test-setup, d-behaviour-tests, d-verification honoured.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-28T17:58:46+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The change is mostly test re-pointing plus a tripwire and a refusal test: check each re-pointed test still distinguishes what it claims

<!-- fr:journal kind=finding scope=spec id=sr-r1-1-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-1 -->
### sr-r1-1-resolved · finding [fixed] · resolves sr-r1-1: A test the spec never mentions pins tick/complete_phase as plan_ops writers, and a live spec's R9 requires they stay importable

Added R9 (supersedes 2026-11-27 R9 for the two names; drop the two parametrize cases) and the file to the table and shape.

<!-- fr:journal kind=finding scope=spec id=sr-r1-2-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-2 -->
### sr-r1-2-resolved · finding [fixed] · resolves sr-r1-2: The acceptance row falls under strategy: none with no per-row reason, which fr refuses

Added `- plan-state-written-by-record-engine: none — the CI suite: …` to ## Verification.

<!-- fr:journal kind=finding scope=spec id=sr-r1-3-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-3 -->
### sr-r1-3-resolved · finding [fixed] · resolves sr-r1-3: No change fragment, although the PR removes public functions from packages/fr/src

Added R10 and a shape entry: .changes/feat-batch-arch-plan-ops-record.yaml, bump: patch, with the reason.

<!-- fr:journal kind=finding scope=spec id=sr-r1-4-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-4 -->
### sr-r1-4-resolved · finding [fixed] · resolves sr-r1-4: The spec misstates what commit_records does outside a git repo and whether it raises

Reworded Background and the test-helper paragraph.

<!-- fr:journal kind=finding scope=spec id=sr-r1-5-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-5 -->
### sr-r1-5-resolved · finding [fixed] · resolves sr-r1-5: Fixtures in four files sit in git repos, but the spec names only test_journal_cmd as committing

The helper paragraph names all four git-backed files and the plan checks each; the table says so per row.

<!-- fr:journal kind=finding scope=spec id=sr-r1-6-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-6 -->
### sr-r1-6-resolved · finding [fixed] · resolves sr-r1-6: The R6 test does not prove the write-order change unless it uses a refusal the old path raised after writing

R6 now requires the scratch-parse refusal (plus a refactor-gate case); Background (a) reworded.

<!-- fr:journal kind=finding scope=spec id=sr-r1-7-resolved created=2026-11-28T17:58:46+00:00 state=fixed resolves=sr-r1-7 -->
### sr-r1-7-resolved · finding [fixed] · resolves sr-r1-7: Minor line-reference drift in the Which tests change table

The table cites test names instead of line ranges.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-28T17:58:50+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  plan-state-written-by-record-engine: none
row_kinds:
  plan-state-written-by-record-engine: none
run_gate: developer
run_kind: none
```

<!-- fr:journal-schema=4 -->
# Journal: 2026-11-28-retire-plan-ops-tick

<!-- fr:journal kind=discovery scope=plan id=dropped-duplicate-unknown-tick-id created=2026-11-28T18:26:59+00:00 phase=1 -->
### dropped-duplicate-unknown-tick-id · discovery · Dropped test_tick_unknown_step_id; the engine test already pins it (phase 1)

test_v2_plan_ops.py::test_tick_unknown_step_id was dropped; tests/unit/test_record_apply.py::test_an_invalid_record_changes_nothing[unknown tick id] pins the same refusal (R5). The other eight behaviour tests have no exact engine twin (grep of tests/ finds 'unticked steps', 'completing it needs a note' only in test_v2_plan_ops.py) and were kept, re-pointed.

<!-- fr:journal kind=discovery scope=plan id=old-path-red-byte-identity created=2026-11-28T18:26:59+00:00 phase=1 -->
### old-path-red-byte-identity · discovery · Old path leaves a changed phase file behind a refusal (P1.T2.S1 red) (phase 1)

Pointed at fr.plan_ops.tick, test_a_tick_the_scratch_parse_refuses_leaves_every_phase_file_byte_identical FAILED with fr.parser.PlanSchemaError '01.yaml: 1 validation error for PhaseDoc / tasks / Field required' raised from the post-write re-parse, i.e. the write had already landed (file changed). Against the engine it passes with RecordRefusedError 'would leave the plan unparseable' and the bytes unchanged.

<!-- fr:journal kind=discovery scope=plan id=git-backed-assertions-unchanged created=2026-11-28T18:26:59+00:00 phase=1 -->
### git-backed-assertions-unchanged · discovery · No git-backed assertion needed changing because the helper now commits (phase 1)

After re-pointing test_journal_cmd, test_run_cli, test_run_idle and test_v2_full_lifecycle, all 593 tests across the six re-pointed files passed with no fixture or assertion edit; none read the index, staged set or commit count after a helper call. Refactor-gate and manual-note fixtures needed no change either.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-28T18:26:59+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

task adds a changelog fragment, an acceptance row move and verification runs; no production code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-28T18:33:55+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The tripwire misses plain `import fr.plan_ops` + `fr.plan_ops.tick`, relative imports and non-def rebinding in plan_ops.py (phase 1)

tests/unit/test_tripwire_plan_ops_tick_retired.py:32-56 matched only `from fr.plan_ops import`, `from fr import plan_ops [as x]` and `import fr.plan_ops as x`; R2 covers every spelling. The sibling reader in test_plan_ops_split.py:42-59 already resolves relative imports.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-28T18:33:55+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The planted self-test never runs the `import fr.plan_ops as x` alias branch (phase 1)

test_the_walker_finds_each_kind_of_violation (:60-72) left the branch at :42 unexercised, though plan step P1.T4.S1 names it.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-28T18:33:55+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · tests/plan_state.py returns None, not the ApplyOutcome the spec and plan specify (phase 1)

Spec 'The test helper' declares `-> ApplyOutcome`; plan P1.T1.S2 says it returns apply_record(...). Without it no test can check the commit or written set.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-28T18:33:55+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · test_tick_idempotent cannot see a re-stamp, because _now_iso has one-second resolution (phase 1)

test_v2_plan_ops.py:511-524 ticks twice and compares ticked_at; an engine that re-stamped a same-state tick still passes when both calls fall in the same second (plan_ops.py:93). True of the old plan_ops test too; this change only re-pointed it. Fix: move the clock (monkeypatch fr.plan_ops._now_iso) between the two ticks.

<!-- fr:journal kind=review scope=plan id=review-p1-r1 created=2026-11-28T18:33:55+00:00 phase=1 -->
### review-p1-r1 · review · phase 1 code review: 4 findings (3 in scope, fixed; 1 out of scope) (phase 1)

Independent reviewer over spec + plan + code (d2c89a1c6). Raised p1-r1, p1-r2, p1-r3 (in, fixed in the follow-up commit with tests) and p1-r4 (out, filed). Confirmed: R1/R8 deletion and docstring, R3 helper mirrors fr plan edit's repo root, R6 tests distinguish write order (the monkeypatch reaches the engine's call-time import; the no-restore run_id=None path would leave bytes changed), R5 wordings, R9/R10, the acceptance row, no tripwire false positive on fr_dispatch.tick.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-28T18:33:55+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The tripwire misses plain `import fr.plan_ops` + `fr.plan_ops.tick`, relative imports and non-def rebinding in plan_ops.py (phase 1)

violations() now resolves relative imports against the file's package, follows dotted fr.plan_ops.<name> chains, and flags any top-level def/async def/class/assign/import binding of the retired names in plan_ops.py; parametrized self-tests plant each shape, plus a no-false-positive test (fr_dispatch.tick, other plan_ops names).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-28T18:33:55+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The planted self-test never runs the `import fr.plan_ops as x` alias branch (phase 1)

`import fr.plan_ops as q` + `q.tick()` is one of the planted cases.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-28T18:33:55+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: tests/plan_state.py returns None, not the ApplyOutcome the spec and plan specify (phase 1)

tick/complete_phase/_apply return engine.ApplyOutcome.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-28T18:33:55+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: test_tick_idempotent cannot see a re-stamp, because _now_iso has one-second resolution (phase 1)

Pre-existing weakness of the old test; this change re-pointed the call, not the assertion. Not caused by this change.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-28T18:39:11+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The tripwire misses `import fr` followed by `fr.plan_ops.tick()`

tests/unit/test_tripwire_plan_ops_tick_retired.py:73-96 filled module_names only from `from fr import plan_ops` / `import fr.plan_ops`; a bare `import fr` registered nothing, and no planted case covered it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-28T18:39:11+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Refusal tests assert byte-identity of phase files only, and the other re-pointed refusals assert no unchanged plan

tests/unit/test_plan_ops.py `_phase_bytes` globbed `[0-9][0-9].yaml` only, with no git-state check; test_v2_plan_ops.py's unticked and manual-without-note refusals asserted the error alone.

<!-- fr:journal kind=review scope=plan id=lens-review-r1 created=2026-11-28T18:39:11+00:00 -->
### lens-review-r1 · review · lens review (tests): 2 findings, both in scope, fixed

One reviewer per lens; set = {tests}. Raised l-tests-r1, l-tests-r2; both fixed with tests. The sub-point that a write-then-restore engine would also pass the scratch-parse test is true but not acted on: the test pins that no change is left behind, which the old write-then-reparse path fails (recorded in phase 1's discoveries). The shape file matched the diff.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-28T18:39:11+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The tripwire misses `import fr` followed by `fr.plan_ops.tick()`

`fr.plan_ops` is always a module name, so any `fr.plan_ops.<retired>` chain is flagged whatever was imported; planted case `import fr` + `fr.plan_ops.tick()` added.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-28T18:39:11+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Refusal tests assert byte-identity of phase files only, and the other re-pointed refusals assert no unchanged plan

`_phase_bytes` now snapshots every file of the plan plus HEAD and `git status --porcelain --untracked-files=all`; the unticked and manual-without-note refusal tests assert the whole plan dir unchanged.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved-2 created=2026-11-28T18:39:35+00:00 phase=1 state=open resolves=p1-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1791 -->
### p1-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1791] · resolves p1-r4: test_tick_idempotent cannot see a re-stamp, because _now_iso has one-second resolution (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1791.

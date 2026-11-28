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

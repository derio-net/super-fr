<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-harness-vocabulary--batch-harness-vocabulary

<!-- fr:journal kind=hypothesis scope=debug id=dispatch-spelling created=2026-12-18T17:00:21+00:00 -->
### dispatch-spelling · hypothesis · The scanner and dispatch instructions still use the OpenCode 1.x name

The scanner builds its lookup from TOOL_VOCABULARY. It assigns task tool to OpenCode, omits subagent tool, and matches each phrase literally even though the shipped rule uses inline code for the tool id. Exercise both spellings and neutral plan nouns through scan_prose.

<!-- fr:journal kind=repro scope=debug id=red created=2026-12-18T17:00:57+00:00 -->
### red · repro · Regression tests fail before the fix

uv run pytest --fr-ended --no-cov -q tests/unit/test_harness_vocabulary.py tests/unit/test_harness_omp.py tests/unit/test_fr_goal_dispatch_prose.py: 4 failed, 70 passed. Only plain task tool was reported, under OpenCode. Neither Markdown mention was reported. Ordinary nouns passed.

<!-- fr:journal kind=root-cause scope=debug id=stale-names created=2026-12-18T17:01:08+00:00 -->
### stale-names · root-cause · Dispatch vocabulary still describes OpenCode 1.x

fr-goal and the scanner still reserve task tool for OpenCode. The 2.x session records use subagent with agent, leaving task to omp. The literal two-word form also misses inline-code formatting used for these tool ids. Match those phrases, not isolated nouns.

<!-- fr:journal kind=finding scope=debug id=dispatch-names created=2026-12-18T17:05:18+00:00 state=fixed -->
### dispatch-names · finding [fixed] · Identify the right dispatch tool without flagging ordinary nouns

OpenCode 2.x uses the subagent tool with agent, and omp uses the task tool. Corrected fr-goal and both mirrors. The scanner recognizes both plain and inline-code tool phrases outside scoped clauses. Regression tests in test_harness_vocabulary.py, test_harness_omp.py and test_fr_goal_dispatch_prose.py failed before the change.

<!-- fr:journal kind=review scope=debug id=dispatch-review created=2026-12-18T17:08:46+00:00 -->
### dispatch-review · review · No actionable findings

DispatchCheck confirmed OpenCode 2.x uses subagent with agent, and omp uses task. The scanner recognizes plain and backticked tool phrases without flagging ordinary plan nouns.

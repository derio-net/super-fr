<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-gate-records--batch-gate-records

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-24T20:41:06+00:00 -->
### repro · repro · All four defects reproduced on main at e28aeaaeb8 by failing tests

- #2214: tests/unit/test_gate_records.py: a feature of 2026-02 with a recorded merge; the pass went to features/2026-12/x/after-merge/.
- #2223: same file: a ticketed (schema 2) return whose tracked record is named through the product worktree and `..` ends in ValueError from run/boundary.py prepare. A schema 1 run does not show it.
- #2207: tests/unit/test_run_observed_omp.py: the wording for several children gives no dispatch at all.
- #2216: test_plan_steps reads `None: ...` as one step and declares_nothing_to_walk answers False; nothing before deliver says so.

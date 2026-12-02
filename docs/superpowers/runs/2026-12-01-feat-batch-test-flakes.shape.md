```text
packages/fr/src/fr/isolation/
  gc.py        ~ merged-and-clean check: git --no-optional-locks status --porcelain   (R1)
  local.py     ~ _reap_hazard: git --no-optional-locks status --porcelain             (R1)
  preserve.py  ~ _porcelain: git --no-optional-locks status --porcelain=v1 …          (R1)
tests/unit/
  test_isolation_gc_no_optional_locks.py  + 3 argv tests (one per call) and a real-git
                                            test: control (plain status rewrites a
                                            stat-stale index) then the sweep leaves it   (R1)
  test_isolation_preserve.py   ~ fallback test injects on the new argv, asserts it fired (R1)
  test_isolation_decision_core.py ~ bash = shutil.which("bash") before PATH narrows     (R3)
  test_v2_plan_ops.py          ~ tick_idempotent: monkeypatched moving _now_iso         (R4)
tests/scenarios/
  placement-move-and-drift.sh  + require_clean after each `fr acceptance add`           (R2)
docs/acceptance/features/2026-12-02-test-flakes.yaml + isolation-gc-takes-no-index-lock: ci
docs/explainers/fr-isolation.md ~ reviewed stamp
.changes/feat-batch-test-flakes.yaml + patch
```

```text
isolation up ─► detached gc sweep ─► git --no-optional-locks status (no index.lock)
acceptance add ─► git add / commit ─► committed (no lock race) ─► require_clean ✓
placement move ─► dirty_workspaces: clean ─► interrupted move writes its state file
```

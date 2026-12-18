<!-- fr:journal-schema=6 -->
# Journal: 2026-12-planless-debug-queue--planless-debug-queue

<!-- fr:journal kind=repro scope=debug id=0088855c4e31 created=2026-12-18T05:20:26+00:00 -->
### 0088855c4e31 · repro · A delivered debug PR waits for a gate it cannot run

Reported dry-drive facts: delivered fr-debugging@1 without a plan, no gate label, pre_ops=true and pre_ops_unread="a run emitted no plan". read_cursor feeds that doubt to old_pre and plan_holds even on a green approved head. The ops gate requires a plan. Reproduce with synthetic placement artifacts, not a live drive.

<!-- fr:journal kind=hypothesis scope=debug id=1ad6de8dee97 created=2026-12-18T05:21:33+00:00 -->
### 1ad6de8dee97 · hypothesis · The plan fold loses workflow identity

read_cursor projects each matching document to run and plan paths only. A complete debug run and a broken planned run then look identical. Test the exemption only on placement records tied to the PR and matching the known planless workflow; a PR-head cursor, a name alone, or a conflicting plan must never qualify.

<!-- fr:journal kind=root-cause scope=debug id=87ca64048cd5 created=2026-12-18T05:26:52+00:00 -->
### 87ca64048cd5 · root-cause · Plan-only projection conflates absent and intentionally inapplicable plans

RED before the fix: uv run pytest --fr-ended --no-cov -q tests/unit/test_triage_planless_debug.py::test_delivered_debug_enters_the_train. A real Checkout and origin/fr via collect_facts_counted, attributed pr_open_queue, fact_cursors and plan_queue produced gate-held despite delivered and approved. Planless proof must come from the same pinned feature, then meet independent batch intent at attribution. The plan reader, legacy label semantics and ops command refusal are correct without that proof.

<!-- fr:journal kind=finding scope=debug id=debug-planless created=2026-12-18T05:30:35+00:00 state=fixed -->
### debug-planless · finding [fixed] · Corroborate planless delivery at the batch attribution boundary

The pinned placement must show one complete fr-debugging@1 run, its own identity and journal, this pushed head and PR, no plan, and no workflow override. Facts 25 keep the evidence separate from the fail-closed raw plan verdict. Only the matching trusted debug dispatch uses it, including on carried facts. Existing and explicit gates remain authoritative. The red reader-to-train regression now passes; 233 focused tests passed including legacy labels, mixed runs, invalid plans, the board and the ops command refusal.

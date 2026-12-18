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

<!-- fr:journal kind=review scope=debug id=planless-review created=2026-12-18T05:41:06+00:00 -->
### planless-review · review · Separate-context review of reader and admission

PlanlessReview raised d-r1, d-r2 and d-r3. All three reproduced before the review fixes. Seven additional red regressions including those three now pass in the real-placement test file.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-18T05:41:06+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Another active part of the branch can hold a plan

The layout can select a single feature even though another unmerged part holds pre-merge work.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-18T05:41:06+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · A done step can still carry contradictory or open units

A phase marker, a second state on a flat unit, or a dispatch without a return must not prove completion.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-18T05:41:06+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · The referenced journal must be readable

A malformed entry header passed the initial nonblank file check.

<!-- fr:journal kind=finding scope=debug id=carry-proof created=2026-12-18T05:41:06+00:00 state=open -->
### carry-proof · finding [open] · Inconsistent carried proof or workflow contract

Independent review found a stale proof could clear a different plan verdict and step names did not guarantee the workflow outputs.

<!-- fr:journal kind=finding scope=debug id=dispatch-join created=2026-12-18T05:41:06+00:00 state=open -->
### dispatch-join · finding [open] · Ambiguous attribution and dropped gate labels

Two batch intents could use the same PR and the board dropped the linked PR's open labels.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-18T05:41:06+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Another active part of the branch can hold a plan

Reject other active claims in the pinned feature index. A two-part placement with a sibling pre-merge plan is held.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-18T05:41:06+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: A done step can still carry contradictory or open units

Require matching flat history without a unit state or open attempt and a successful last attempt. The test covers closed attempts and five contradictory histories.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-18T05:41:06+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: The referenced journal must be readable

Parse the matching journal and withhold proof on an invalid header or wrong scope. The malformed journal now holds the queue.

<!-- fr:journal kind=finding scope=debug id=carry-proof-resolved created=2026-12-18T05:41:06+00:00 state=fixed resolves=carry-proof -->
### carry-proof-resolved · finding [fixed] · resolves carry-proof: Inconsistent carried proof or workflow contract

Bind to the run, exact delivered cursor, and only the no-plan doubt. Require the resolved flat workflow to declare its debug, journal and PR outputs. The concrete layout separates a PR body from run YAML, covered by a positive control.

<!-- fr:journal kind=finding scope=debug id=dispatch-join-resolved created=2026-12-18T05:41:06+00:00 state=fixed resolves=dispatch-join -->
### dispatch-join-resolved · finding [fixed] · resolves dispatch-join: Ambiguous attribution and dropped gate labels

Count active branch claims before filtering to a named selection, and carry the open labels to linked PRs. Both orders and the fresh and saved board are covered.

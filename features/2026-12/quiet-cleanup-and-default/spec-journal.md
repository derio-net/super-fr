<!-- fr:journal-schema=6 -->
# Journal: 2026-12-09-quiet-cleanup-and-default

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-07-cleanup-and-default-p2 created=2026-12-09T10:05:17+00:00 -->
### phase-split-2026-12-07-cleanup-and-default-p2 · decision · ask: R42, runner dispatch under quiet

Copied from the spec journal of 2026-12-03-metadata-off-product-branch when the spec was split into the epic metadata-off-product-branch (its decision d36).

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-07-cleanup-and-default-p3 created=2026-12-09T10:05:20+00:00 -->
### phase-split-2026-12-07-cleanup-and-default-p3 · decision · ask: R39 to R41, the default of fr settings init and the deprecation notice

Copied from the spec journal of 2026-12-03-metadata-off-product-branch when the spec was split into the epic metadata-off-product-branch (its decision d36).

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-07-cleanup-and-default-p4 created=2026-12-09T10:05:22+00:00 -->
### phase-split-2026-12-07-cleanup-and-default-p4 · decision · ask: R49 and R50, the org rollout script

Copied from the spec journal of 2026-12-03-metadata-off-product-branch when the spec was split into the epic metadata-off-product-branch (its decision d36).

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-07-cleanup-and-default-p2 created=2026-12-09T10:05:24+00:00 -->
### tier-2026-12-07-cleanup-and-default-p2 · decision · changes the dispatch reachability gate that fr apply and the bridge rely on, across four packages

Copied from the spec journal of 2026-12-03-metadata-off-product-branch when the spec was split into the epic metadata-off-product-branch (its decision d36).

<!-- fr:journal kind=decision scope=spec id=s5-forward-only created=2026-12-19T05:32:55+00:00 -->
### s5-forward-only · decision · D24: already quiet is normal; repair forward only, app optional (D10)

Operator clarification relayed for S5: “Some repos have already been migrated though, we’ll create the script nonetheless, it may be needed for repairs. No undo after move to quiet.” Healthy quiet is a no-op. Only selected, supported forward repairs and positively identified resumptions; never overwrite unknowns. This delivery does not authorize rollout, app installation or gate passes.

<!-- fr:journal kind=discovery scope=spec id=s5-adoption created=2026-12-19T05:33:09+00:00 -->
### s5-adoption · discovery · Native adoption inferred historical reviews; re-review before advancing

At main 9120a5d08c22, fr 10.1.1 rejected the moved plan ceiling <10.0.0. Widened only its ceiling to <11.0.0 using the registered repair result. The preview and adoption resolved the former plan id to the existing unowned feature. Cursor implement, four pending phases; spec-review and plan-review inferred from presence, not evidence of fresh review. S4 switch and waves 31–33 confirmed by orchestrator (six closeouts, no open placement-defect). R41 remains off until a separate PR. Reconcile against S6 clean layout and current train protections, independently review both artifacts and run self-review before advance.

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-07-cleanup-and-default-p4 created=2026-12-19T05:35:48+00:00 -->
### tier-2026-12-07-cleanup-and-default-p4 · decision · The operator clarification requires safe, one-way resumption across interrupted remote writes, trust decisions and partial clones.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-19T05:39:07+00:00 lens=errors -->
### lens-errors-1 · lens · A missing input must never look like an empty plan set or consent to remigrate, repeat a write or change a protected ref.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-19T05:40:17+00:00 lens=tests -->
### lens-tests-1 · lens · Exercise real pushed roots and retry effects in isolated fixtures without any external dispatch or rollout.

<!-- fr:journal kind=review scope=spec id=s5-spec-rereview created=2026-12-19T05:42:00+00:00 -->
### s5-spec-rereview · review · Supplemental independent spec review: SfiveSpec (fr-spec-reviewer), seven in scope

After inferred adoption, before advance. Reviewed 441c4a4 against v10.1.1. Fixed all in 76f220c: s1 settings and carried config go through move; s2 durable tracking with retry; s3 positive live-root evidence; s4 app choice tracked independently of rule repair; s5 config and removal land before completion; s6 offline candidate verification; s7 design boundaries. No new operator decision or replayed cursor step.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-19T05:42:19+00:00 lens=security -->
### lens-security-1 · lens · Check operator consent, placement provenance, redaction and train credential and protection boundaries.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-19T05:42:28+00:00 lens=simplicity -->
### lens-simplicity-1 · lens · Keep one eligibility decision across initialization and adoption and one release rule across entry points.

<!-- fr:journal kind=decision scope=spec id=s5-dispatch-pin created=2026-12-19T10:00:08+00:00 -->
### s5-dispatch-pin · decision · D28: quiet dispatch is pinned to the applied plan and spec (operator decision, l-security-r1)

Relayed by the orchestrator (t150) as the operator decision: "pin. Bind work to the applied plan and spec. Refuse changed or unpinned execution inputs until reapplied. Allow only non-executable progress updates. Require a trustworthy record of the applied snapshot; an editable issue alone does not establish approval. Record in spec/journal and implement red-first, no protection change or risk deferral. Prove changes after apply, missing/legacy and edited markers fail closed, progress-only edits work, fresh apply intentionally reauthorizes, and workers consume the verified bytes not a moving ref. Report concrete authority design and any operational prerequisite before relying on it; if no trustworthy anchor is available, hold. No live dispatch or provisioning."

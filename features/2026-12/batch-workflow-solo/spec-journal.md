<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-workflow-solo

<!-- fr:journal kind=discovery scope=spec id=issue-1655 created=2026-12-20T15:44:44+00:00 input=true -->
### issue-1655 · discovery · S3: every flow is a workflow — fr-debugging and ad-hoc flows as manifests, steps declare stations, staffing: solo

Part of the event-driven, à la carte epic (#1652). Depends on: S1, S2.

- fr-debugging and the other ad-hoc flows become workflow manifests.
- Every step declares the station (agent role) that does it.
- A step boundary is a commit, pushed according to the mode.
- `staffing: solo` — one session drives the cursor and runs each step's declared agent as a subagent — formalises what fr-goal does today and stays the default.

Proposed decision for S3/S4: no coordinating Station per workflow. A workflow is coordinated mechanically by its cursor and the Router; its exceptions escalate to the Orchestrator (one per space), with an optional `coordinator:` opt-in for workflows outside software. A wave can itself be a workflow under this model. Reasoning and evidence: https://github.com/derio-net/super-fr/issues/1730#issuecomment-7220757858

Start design independently of #1189. A minimal `fr-debugging` manifest already exists; generalize roles, durable step commits and solo staffing instead of rebuilding that cursor. Integrate against #1952 / #2080 after the lifecycle stabilizes: `ops-pre` holds merge, `ops-post` instances have independent evidence and all required instances must finish. Honor quiet/stealth artifact placement. Resolve the planless case with #1866 and step-level CI proof with #1748. This contract feeds #1656 and #1659.

<!-- fr:journal kind=discovery scope=spec id=earlier-design created=2026-12-20T15:44:44+00:00 -->
### earlier-design · discovery · Earlier S3 decisions are design input, not evidence for this run

The earlier S3 journal's scope, solo, continuity, follow-up and publication decisions cover delivery and standalone spec, plan and review only. A single driver runs skill work and named children, with independent review. An optional justified coordinator is the same driver; every standalone stop carries a handoff. Use one typed run declaration, pre-delivery tester proof and split ops gates. Publish each repo boundary under policy and recommend quiet for low CI cost. No Router, setup, maintenance, new CI lane or extra plan. The split lifecycle and quiet dispatch pins have since landed. The new legacy admission exception is the subject of question 1.

<!-- fr:journal kind=decision scope=spec id=legacy-delivered created=2026-12-20T15:44:44+00:00 decided_by=operator -->
### legacy-delivered · decision · Retain the verified exception only for already-delivered legacy debug batches

Keep the existing narrowly verified exception for already-delivered debug batches. Require a reviewed declaration before unfinished fixes deliver.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-20T15:44:44+00:00 decided_by=operator -->
### verification · decision · Candidate scenarios and four pre-merge client walks

Keep candidate scenarios plus operator-led client-live walks on Claude Code, OpenCode, Hermes and omp before merge. No post-merge hold.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-20T15:44:44+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Roles and placement evidence confer no additional authority

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-20T15:44:44+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Failed publication and unreadable obligations cannot advance work

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-20T15:44:44+00:00 lens=simplicity step=brainstorm -->
### lens-simplicity-1 · lens · Keep one cursor and reuse lifecycle owners

<!-- fr:journal kind=finding scope=spec id=first-review-s1 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s1 · finding [open] (reviewer: in scope) · The Test Plan creates a post-merge outcome obligation despite the operator's decision

spec.py:678-681 treats unrecognised prose as a step.

<!-- fr:journal kind=finding scope=spec id=first-review-s2 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s2 · finding [open] (reviewer: in scope) · The four client-live walks have no executable scenario

verification/walk.py:132-149 refuses missing scenarios.

<!-- fr:journal kind=finding scope=spec id=first-review-s3 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s3 · finding [open] (reviewer: in scope) · Standalone adoption cannot reach the promised document reviews

run/adopt.py:392-410 infers past them.

<!-- fr:journal kind=finding scope=spec id=first-review-s4 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s4 · finding [open] (reviewer: in scope) · Legacy debug transition conflicts with the exclusive followup writer

Sections B and D conflict after the fix.

<!-- fr:journal kind=finding scope=spec id=first-review-s5 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s5 · finding [open] (reviewer: in scope) · Freezing only the cursor resolver leaves legacy verification and PR readers on the new shape

verification/rows.py:208 and record/pr_body.py:1845 also read manifests.

<!-- fr:journal kind=finding scope=spec id=first-review-s6 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s6 · finding [open] (reviewer: in scope) · Planless operations lack an execution and evidence-writing contract

ops/gate.py:862 and ops/evidence.py:160 assume a plan.

<!-- fr:journal kind=finding scope=spec id=first-review-s7 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s7 · finding [open] (reviewer: in scope) · The existing ops-pre pass does not bind the reviewed operation set

triage/approval.py:562 checks product identity alone.

<!-- fr:journal kind=finding scope=spec id=first-review-s8 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s8 · finding [open] (reviewer: in scope) · Post-merge pass attribution cannot distinguish sibling runs sharing an instance

verification/labels.py:193 and triage/pr_gates.py:53 use PR-wide evidence.

<!-- fr:journal kind=finding scope=spec id=first-review-s9 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s9 · finding [open] (reviewer: in scope) · A standalone handoff is persisted after the boundary that must contain it

B and C disagree at a crash point.

<!-- fr:journal kind=finding scope=spec id=first-review-s10 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s10 · finding [open] (reviewer: in scope) · Attempt revision checks do not account for legitimate writes during an issued unit

run/units.py:214 allows claim after issue.

<!-- fr:journal kind=finding scope=spec id=first-review-s11 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s11 · finding [open] (reviewer: in scope) · Repeated quiet publications cannot obtain distinct ask-policy approvals at an unchanged product head

git_policy/ask.py:113 derives a repeated id.

<!-- fr:journal kind=finding scope=spec id=first-review-s12 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### first-review-s12 · finding [open] (reviewer: in scope) · Nested CLI execution and flat phase attempts have no unambiguous schema-2 rule

run_cmd.py:949-960 and 2402-2440 have distinct execution paths.

<!-- fr:journal kind=discovery scope=spec id=first-review-notes created=2026-12-20T16:02:18+00:00 -->
### first-review-notes · discovery · Earlier multi-agent review notes: 12 findings, not the verified review receipt

Original IDs s1–s12 retained under first-review- because the omp reader cannot attribute a multi-agent result. The subsequent individual review is the evidence for this step.
SoloSpecReview compared operator decisions and all requirements to workflow/model.py, check.py and resolve.py, three shipped shapes, standalone skills, run_cmd.py, run/{steps,units,liveness,brief,adopt}.py, record application, review gates, runner protocols and adapters, placement pins and writers, consent, CI witnesses, ops and tester commands, gate markers, triage attribution, close-out and seven matrix rows. Findings s1 through s12 are in scope. No outside findings.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The legacy exception has no proof that delivery preceded the cutover

triage/cursor.py:164-203 proves current delivery only.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · Schema 2 leaves operator gates on loop members without an execution rule

run_cmd.py:2913-2933 has no member gate path.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · A pending quiet boundary can ride another feature's publication

git_policy/push.py:533-567 sends every vetted outgoing commit.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · No same-run correction path exists for a reviewed debug declaration

run_cmd.py:2960-2976 amendments cannot reopen dependents.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · Qualified gate passes need an explicit trust and release-reader contract

scripts/release_forge.py:350-374 currently sees label proof.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · The direct gate-pass route still permits evidence exemptions incompatible with typed obligations

commands/gate_cmd.py:617-671 allows shortcuts.

<!-- fr:journal kind=finding scope=spec id=s19 created=2026-12-20T16:02:18+00:00 state=open review_scope=in -->
### s19 · finding [open] (reviewer: in scope) · Typed debug operations bypass validation that currently lives in plan self-review

plan_review/checks.py:617-708 rejects stubs and print-only operations.

<!-- fr:journal kind=review scope=spec id=spec-review-final created=2026-12-20T16:02:18+00:00 -->
### spec-review-final · review · Independent spec review: 7 findings

SoloSpecFinal checked the corrected spec independently against the recorded decisions, three shipped shapes and agents, workflow model, configuration trust, adoption, run commands, attempt and review evidence, placement pins and writers, bridge and adapters, proof freshness, queue attribution, ops and tester commands, gate and release authority, client-live and candidate contracts. Seven in scope, no outside findings. Test cross-feature isolation, cutover, alternate pass paths and independent reader agreement.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-20T16:02:18+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · Exercise recovery crossings and same-head or sibling obligation changes across placements

<!-- fr:journal kind=decision scope=spec id=tier-workflow-solo-p1 created=2026-12-20T16:02:18+00:00 -->
### tier-workflow-solo-p1 · decision · Version-aware resolution spans adoption, shape compatibility and protected configuration.

<!-- fr:journal kind=decision scope=spec id=phase-split-workflow-solo-p2 created=2026-12-20T16:02:18+00:00 -->
### phase-split-workflow-solo-p2 · decision · tier: attempt CAS and handoff evidence require separate review of racing returns.

<!-- fr:journal kind=decision scope=spec id=phase-split-workflow-solo-p3 created=2026-12-20T16:02:18+00:00 -->
### phase-split-workflow-solo-p3 · decision · tier: publication across three placements and proof freshness require fault-injection review.

<!-- fr:journal kind=decision scope=spec id=phase-split-workflow-solo-p4 created=2026-12-20T16:02:18+00:00 -->
### phase-split-workflow-solo-p4 · decision · tier: typed follow-up and tester receipts cross a host trust boundary.

<!-- fr:journal kind=decision scope=spec id=phase-split-workflow-solo-p5 created=2026-12-20T16:02:18+00:00 -->
### phase-split-workflow-solo-p5 · decision · tier: shared gate authority and final joins cross forge and placement evidence owners.

<!-- fr:journal kind=finding scope=spec id=first-review-s1-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s1 -->
### first-review-s1-resolved · finding [fixed] · resolves first-review-s1: The Test Plan creates a post-merge outcome obligation despite the operator's decision

Test Plan now begins with Nothing to walk.

<!-- fr:journal kind=finding scope=spec id=first-review-s2-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s2 -->
### first-review-s2-resolved · finding [fixed] · resolves first-review-s2: The four client-live walks have no executable scenario

Verification names the operator scenario; link the row when the script ships, without crediting a synthetic walk.

<!-- fr:journal kind=finding scope=spec id=first-review-s3-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s3 -->
### first-review-s3-resolved · finding [fixed] · resolves first-review-s3: Standalone adoption cannot reach the promised document reviews

B caps read-only inference at the requested review and checks proof before adoption.

<!-- fr:journal kind=finding scope=spec id=first-review-s4-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s4 -->
### first-review-s4-resolved · finding [fixed] · resolves first-review-s4: Legacy debug transition conflicts with the exclusive followup writer

B requires a declaration-only debug return followed by fresh review.

<!-- fr:journal kind=finding scope=spec id=first-review-s5-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s5 -->
### first-review-s5-resolved · finding [fixed] · resolves first-review-s5: Freezing only the cursor resolver leaves legacy verification and PR readers on the new shape

B routes every run-bound consumer through version-aware resolution.

<!-- fr:journal kind=finding scope=spec id=first-review-s6-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s6 -->
### first-review-s6-resolved · finding [fixed] · resolves first-review-s6: Planless operations lack an execution and evidence-writing contract

D carries a pinned run through every op and uses pre and post debug evidence ledgers.

<!-- fr:journal kind=finding scope=spec id=first-review-s7-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s7 -->
### first-review-s7-resolved · finding [fixed] · resolves first-review-s7: The existing ops-pre pass does not bind the reviewed operation set

D binds pre authority to reviewed obligations even at unchanged HEAD.

<!-- fr:journal kind=finding scope=spec id=first-review-s8-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s8 -->
### first-review-s8-resolved · finding [fixed] · resolves first-review-s8: Post-merge pass attribution cannot distinguish sibling runs sharing an instance

D requires qualified post markers and their complete join.

<!-- fr:journal kind=finding scope=spec id=first-review-s9-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s9 -->
### first-review-s9-resolved · finding [fixed] · resolves first-review-s9: A standalone handoff is persisted after the boundary that must contain it

B includes handoff and pause in the receipt before publication.

<!-- fr:journal kind=finding scope=spec id=first-review-s10-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s10 -->
### first-review-s10-resolved · finding [fixed] · resolves first-review-s10: Attempt revision checks do not account for legitimate writes during an issued unit

C specifies immutable issue and validated predecessor transitions including preimages.

<!-- fr:journal kind=finding scope=spec id=first-review-s11-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s11 -->
### first-review-s11-resolved · finding [fixed] · resolves first-review-s11: Repeated quiet publications cannot obtain distinct ask-policy approvals at an unchanged product head

C scopes state-only decisions to a single payload including the first boundary.

<!-- fr:journal kind=finding scope=spec id=first-review-s12-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=first-review-s12 -->
### first-review-s12-resolved · finding [fixed] · resolves first-review-s12: Nested CLI execution and flat phase attempts have no unambiguous schema-2 rule

A rejects nested CLI and gives executing loops explicit phase attempts.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The legacy exception has no proof that delivery preceded the cutover

D freezes the first collection tip and requires matching proof there and now.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: Schema 2 leaves operator gates on loop members without an execution rule

A refuses operator gates inside loops at validation and execution.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: A pending quiet boundary can ride another feature's publication

C guards the entire shared outgoing placement range for every publisher.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: No same-run correction path exists for a reviewed debug declaration

D defines previewed same-run reopening before merge and forbids amendments.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: Qualified gate passes need an explicit trust and release-reader contract

D requires trusted writer and complete join for driver and independent checker.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: The direct gate-pass route still permits evidence exemptions incompatible with typed obligations

D applies qualified proof and ordering to direct gate pass and retries.

<!-- fr:journal kind=finding scope=spec id=s19-resolved created=2026-12-20T16:02:18+00:00 state=fixed resolves=s19 -->
### s19-resolved · finding [fixed] · resolves s19: Typed debug operations bypass validation that currently lives in plan self-review

D shares semantic operation checks and refuses impossible dependencies.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-20T16:02:36+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  solo-boundaries: none
  solo-ci: none
  solo-debug: none
  solo-lifecycle: none
  solo-live-handoff: none
  solo-manifests: none
  solo-tickets: none
row_kinds:
  solo-boundaries: candidate
  solo-ci: candidate
  solo-debug: candidate
  solo-lifecycle: candidate
  solo-live-handoff: client-live
  solo-manifests: candidate
  solo-tickets: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-21T13:06:34+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk after merge. The live client walks are owed before merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)

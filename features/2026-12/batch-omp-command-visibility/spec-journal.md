<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-omp-command-visibility

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-31T18:19:44+00:00 input=true -->
### brief · discovery · Batch omp-command-visibility: super-fr#2390

Batch `omp-command-visibility` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Show the original bash command in omp approval cards and honor existing allow rules.

super-fr#2390, "omp: the FR_HARNESS_FR prefix on every bash call hides the command in approval
cards and defeats bash.patterns allow rules". The omp extension prefixes ordinary bash commands
with an export. In ACP the prefix displaces the operator's command in approval cards and
prevents whole-command allow rules from matching. Note: Keep the user's command visible and
eligible for its existing approval rule. Preserve the fr identity check, harness detection and
approval guards, including for commands that invoke fr indirectly.

Why together: Independent wave 40 omp integration defect. Keep bash commands readable in ACP
and preserve normal allow-rule matching without relaxing approval policy or the binary pin,
including indirect calls. Keep harness detection and transcript compatibility. Use isolated
verification, no changes to live harnesses or approval settings. Use targeted checks and
configured fast tier, full suite in CI. Keep PR draft; do not approve or merge.

Done when (issue): a card shows the command as the agent wrote it, at least for commands that
do not call fr; with an allow rule for `git status*`, a plain `git status` in an `omp acp`
session runs without a card; a shell fr that differs from the hooks' fr is still refused.
Not in scope: omp's own prompting.

<!-- fr:journal kind=discovery scope=spec id=omp-env-measured created=2026-12-31T18:19:44+00:00 -->
### omp-env-measured · discovery · omp 19.9.1 passes process.env set by the end of session_start to every bash call

Measured with a probe extension under a real `omp acp`, a throwaway HOME and a mock model. The
table is in the spec's Background. omp refreshes its cached shell config after the main
session's session_start handlers, so a later write (in tool_call) does not arrive.
`pi.pi.settings.getShellConfig().env` shows what the shell gets, a dropped value included.

<!-- fr:journal kind=decision scope=spec id=q1-repair created=2026-12-31T18:19:44+00:00 decided_by=operator -->
### q1-repair · decision · Re-pin the next call only after a command that names FR_HARNESS or FR_HARNESS_FR

decider: operator. Not after source, `.` or eval, whose next call would show the prefix; not never. A sourced file that changes the pin silently is a stated limit.

<!-- fr:journal kind=decision scope=spec id=q2-verification created=2026-12-31T18:19:44+00:00 decided_by=operator -->
### q2-verification · decision · Verify with the candidate strategy; no operator check after the release

decider: operator. A scenario drives the real omp acp in a throwaway home with a mock model. CI has no omp, so the bun tests cover it there.

<!-- fr:journal kind=decision scope=spec id=env-with-fallback created=2026-12-31T18:19:44+00:00 decided_by=operator -->
### env-with-fallback · decision · Deliver the pin through omp's environment, checked per call, with the prefix as the fallback

Prefixing only commands that call fr loses the pin for indirect calls. Env delivery alone fails open where omp drops the variable (a project .env, an older omp). The per-call check keeps the pin in both.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-31T18:53:26+00:00 -->
### spec-plan-review-1 · review · independent spec and plan review of the first draft: 11 findings

reviewer: SpecPlanReviewer, in an attempt that a corrected plan superseded. Its s1 to s11 are recorded here as first-review-1 to first-review-11, all in scope. The spec and the plan were corrected and reviewed again by a fresh reviewer.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-2 created=2026-12-31T18:53:26+00:00 -->
### spec-plan-review-2 · review · independent spec and plan review of the corrected text: 5 findings

reviewer: SpecPlanReviewer2. s12 to s16, all in scope, fixed in the spec. It found that the answers to the first review hold.

<!-- fr:journal kind=finding scope=spec id=first-review-1 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-1 · finding [open] (reviewer: in scope) · R4's re-pin mark is cleared at the next tool_call, so a denied, blocked, parallel or backgrounded re-pin loses the pin

The mark now ends only with the reported end of a restoring call that started after every naming call ended. omp's events for finished, denied and backgrounded calls were measured (Background).

<!-- fr:journal kind=finding scope=spec id=first-review-2 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-2 · finding [open] (reviewer: in scope) · R6 misses marker.ts frPaths: a pinned process.env can make frEnabled false and open the edit and shell gates

R6 names `fr settings paths`; frPaths starts its child without the pin.

<!-- fr:journal kind=finding scope=spec id=first-review-3 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-3 · finding [open] (reviewer: in scope) · Writing the identity into process.env replaces an inherited absolute-path pin, so later fr calls resolve through PATH

writePin remembers an inherited absolute path and resolveFr keeps using it.

<!-- fr:journal kind=finding scope=spec id=first-review-4 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-4 · finding [open] (reviewer: in scope) · The direnv limit is a new fail-open that no operator decision accepts

R3 now keeps the prefix when a direnv file for the call names a variable.

<!-- fr:journal kind=finding scope=spec id=first-review-5 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-5 · finding [open] (reviewer: in scope) · An operator `!` command that changes the pin in the shared kept shell does not trigger a re-pin

A `!` command that names a variable marks the session.

<!-- fr:journal kind=finding scope=spec id=first-review-6 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-6 · finding [open] (reviewer: in scope) · With no identity "both values" can never hold, so every call is prefixed

R3 and R5 compare with what the extension wrote, FR_HARNESS alone without an identity.

<!-- fr:journal kind=finding scope=spec id=first-review-7 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-7 · finding [open] (reviewer: in scope) · Unspecified which text namesPin reads and whether own commands or blocked calls clear the mark

It reads the text after a copied prefix is off; own commands and calls that never ran change nothing.

<!-- fr:journal kind=finding scope=spec id=first-review-8 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-8 · finding [open] (reviewer: in scope) · Two rows name a scenario that never exercises R5 to R9

The scenario has ten points; 6 to 10 cover R5 to R9.

<!-- fr:journal kind=finding scope=spec id=first-review-9 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-9 · finding [open] (reviewer: in scope) · Plan: runFr with a caller env, the detached-unbind test, shells.remember wording, the scenario registry

target: plan. All four are in P1.T1.S1, P1.T2.S1, P1.T2.S2 and P1.T4.S1.

<!-- fr:journal kind=finding scope=spec id=first-review-10 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-10 · finding [open] (reviewer: in scope) · Plan: tasks 3 to 5 have no refactor step or reason

target: plan. Each now has a reason.

<!-- fr:journal kind=finding scope=spec id=first-review-11 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### first-review-11 · finding [open] (reviewer: in scope) · The Design shape leaves out files that the change touches

The shape lists them.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · A call that names a variable gets the prefix itself, which shows #2390 on every command that mentions the pin

A naming call is judged without its own entry; scenario point 4 checks that it is shown as written.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · A denied naming call keeps the prefix for the rest of the session

Measured: a denied call has tool_execution_end and no tool_result. Such a call is forgotten.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The direnv check reads a `.env` directory as "no" and can skip the session's own `.envrc`

Regular files only; always from the session's directory up, plus the target of a leading cd.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · R10 and the Limits misstate what is pinned

`!` commands carry the pin only while omp's environment holds it; MCP children are stated as not established.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-31T18:53:26+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · Plan: subagent and no-id tool_results never reach the mark, and the remembered fr path has no test reset seam

target: plan. The spec now requires both (The mark; fr's own children). The executor builds from the spec, so the plan's steps did not need a change.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-31T18:53:26+00:00 lens=security step=spec-plan-review -->
### lens-security-1 · lens · Both reviewers: the pin is a guard, so check the code once more for ways it is lost without notice

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-31T18:53:26+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · The mark depends on the order of omp's events for parallel, denied and backgrounded calls

<!-- fr:journal kind=finding scope=spec id=first-review-1-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-1 -->
### first-review-1-resolved · finding [fixed] · resolves first-review-1: R4's re-pin mark is cleared at the next tool_call, so a denied, blocked, parallel or backgrounded re-pin loses the pin

The mark now ends only with the reported end of a restoring call that started after every naming call ended. omp's events for finished, denied and backgrounded calls were measured (Background).

<!-- fr:journal kind=finding scope=spec id=first-review-2-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-2 -->
### first-review-2-resolved · finding [fixed] · resolves first-review-2: R6 misses marker.ts frPaths: a pinned process.env can make frEnabled false and open the edit and shell gates

R6 names `fr settings paths`; frPaths starts its child without the pin.

<!-- fr:journal kind=finding scope=spec id=first-review-3-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-3 -->
### first-review-3-resolved · finding [fixed] · resolves first-review-3: Writing the identity into process.env replaces an inherited absolute-path pin, so later fr calls resolve through PATH

writePin remembers an inherited absolute path and resolveFr keeps using it.

<!-- fr:journal kind=finding scope=spec id=first-review-4-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-4 -->
### first-review-4-resolved · finding [fixed] · resolves first-review-4: The direnv limit is a new fail-open that no operator decision accepts

R3 now keeps the prefix when a direnv file for the call names a variable.

<!-- fr:journal kind=finding scope=spec id=first-review-5-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-5 -->
### first-review-5-resolved · finding [fixed] · resolves first-review-5: An operator `!` command that changes the pin in the shared kept shell does not trigger a re-pin

A `!` command that names a variable marks the session.

<!-- fr:journal kind=finding scope=spec id=first-review-6-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-6 -->
### first-review-6-resolved · finding [fixed] · resolves first-review-6: With no identity "both values" can never hold, so every call is prefixed

R3 and R5 compare with what the extension wrote, FR_HARNESS alone without an identity.

<!-- fr:journal kind=finding scope=spec id=first-review-7-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-7 -->
### first-review-7-resolved · finding [fixed] · resolves first-review-7: Unspecified which text namesPin reads and whether own commands or blocked calls clear the mark

It reads the text after a copied prefix is off; own commands and calls that never ran change nothing.

<!-- fr:journal kind=finding scope=spec id=first-review-8-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-8 -->
### first-review-8-resolved · finding [fixed] · resolves first-review-8: Two rows name a scenario that never exercises R5 to R9

The scenario has ten points; 6 to 10 cover R5 to R9.

<!-- fr:journal kind=finding scope=spec id=first-review-9-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-9 -->
### first-review-9-resolved · finding [fixed] · resolves first-review-9: Plan: runFr with a caller env, the detached-unbind test, shells.remember wording, the scenario registry

target: plan. All four are in P1.T1.S1, P1.T2.S1, P1.T2.S2 and P1.T4.S1.

<!-- fr:journal kind=finding scope=spec id=first-review-10-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-10 -->
### first-review-10-resolved · finding [fixed] · resolves first-review-10: Plan: tasks 3 to 5 have no refactor step or reason

target: plan. Each now has a reason.

<!-- fr:journal kind=finding scope=spec id=first-review-11-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=first-review-11 -->
### first-review-11-resolved · finding [fixed] · resolves first-review-11: The Design shape leaves out files that the change touches

The shape lists them.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: A call that names a variable gets the prefix itself, which shows #2390 on every command that mentions the pin

A naming call is judged without its own entry; scenario point 4 checks that it is shown as written.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: A denied naming call keeps the prefix for the rest of the session

Measured: a denied call has tool_execution_end and no tool_result. Such a call is forgotten.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The direnv check reads a `.env` directory as "no" and can skip the session's own `.envrc`

Regular files only; always from the session's directory up, plus the target of a leading cd.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: R10 and the Limits misstate what is pinned

`!` commands carry the pin only while omp's environment holds it; MCP children are stated as not established.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-31T18:53:26+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: Plan: subagent and no-id tool_results never reach the mark, and the remembered fr path has no test reset seam

target: plan. The spec now requires both (The mark; fr's own children). The executor builds from the spec, so the plan's steps did not need a change.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-31T18:54:32+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  omp-command-as-written: none
  omp-pin-delivery-docs: none
  omp-pin-keeps-fr-working: none
  omp-pin-survives-without-prefix: none
row_kinds:
  omp-command-as-written: candidate
  omp-pin-delivery-docs: none
  omp-pin-keeps-fr-working: candidate
  omp-pin-survives-without-prefix: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-31T22:51:03+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the scenario drives the real omp against the candidate before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)

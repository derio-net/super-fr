<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-run-state-ci-cost

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T00:57:47+00:00 input=true -->
### operator-brief · discovery · Operator brief: #1748 and the goal text

# CI cost of per-step pushes: keep run state off the PR branch, or a bookkeeping lane

Pushing a run's state after every step is where the epic is heading (#1655, D0: "a step boundary is a commit, pushed per placement"). It is also what the Batches page needs for a fresh cursor once the state is distributed (#1731). On a PR branch, every such push is a CI run. Left alone, that multiplies forge CI cost by the number of steps.

## What already exists (#1647, spec `2026-11-24-ci-economy`)
- **Superseded runs:** a newer push to a PR cancels its older run. The spec measured fr's bookkeeping commits as 45% of PR CI runs.
- **Light lane:** a PR that changes nothing installable, nothing under `tests/` and nothing under `.github/` runs `scoped-tests` instead of the full suite.
- **Landed lane:** `main` does not re-run CI on a sha the queue already passed on `fr-queue/**`.
- **Generated files:** the queue regenerates generated files instead of handing back their conflicts.

## What it does not cover
- **The lane is decided by the PR's whole diff against its base** (`ci_lane.py` `pull_request_lane`: merge-base…head), not by what a push changed. A batch PR that touches code is always `full`. So a push that changes only the run cursor runs the full CI: 21 jobs, about 37 job-minutes.
- **Cancellation helps only for quick successions.** fr-goal steps are tens of minutes apart, so every step push would run to completion. A run of about 10 steps would cost about 370 job-minutes, against the 2–4 pushes a run makes today.
- **Cheaper CI per cycle was out of the spec's scope** (#1555, #1340).
- **Local cost is not the issue.** Phase executors run the fast tier (`--fr-scope`), and `deliver` takes CI as its evidence (`tests: ci`). The whole suite already runs only in CI.

## Options
1. **Run state off the PR branch (target).** Push the cursor, step records and journals to a state ref that `ci.yml` does not trigger on. It runs on pushes only to `main` and `fr-queue/**`, and on PRs. This is what the epic's "space" implies; quiet placement already keeps state on the `fr` branch. It costs no CI, and the cursor becomes cheap to read from anywhere (#1731's port).
2. **A bookkeeping lane (interim, if state stays on the PR branch).** Classify a push by its diff from the last head that passed CI. If it changes only run-state paths (`fr.workflow.artifacts.REPO_TRACKED_ARTIFACTS` kinds), run only `validate-artifacts`, and let `ci-ok` trust the prior head's full run. This mirrors how the landed lane trusts the queue's `fr-queue/**` run, and it is sound because nothing installable changed.
3. **Skip draft PRs; run full CI at `deliver` or when the queue marks the PR ready.** Weaker: a phase's regression surfaces only at `deliver`.

Recommendation: 1 as the target, under S3/S4. 2 if per-step pushes land on PR branches before that.

Related: #1652, #1655 (S3), #1656 (S4), #1731 (the board's cursor source), #1647 (CI economy), #1555, #1340.


---
Operator's goal text (as typed):

Specify derio-net/super-fr#1748: the CI cost of per-step run-state pushes. Keep run state off the PR branch, or give bookkeeping commits a lane of their own. Read the issue on the forge first.

Context:
- Epic #1652 (D0 in #1655) heads toward "a step boundary is a commit, pushed per placement", and the Batches page needs a fresh cursor once the state is distributed (#1731). On a PR branch, every such push is a CI run.
- What already exists comes from the ci-economy spec (#1647, `docs/superpowers/implemented/specs/2026-11-24-ci-economy-design.md`, or its live path):
  - superseded runs are cancelled;
  - the light lane runs scoped tests only;
  - the landed lane trusts a sha the queue already tested.
  `scripts/ci_lane.py` and `.github/workflows/ci.yml` are the code.
- Related: #1785 (the queue re-tests a combination whose tree equals its green merge ref) is in wave-28 batch `queue-followups-2`. Don't specify it here, but don't contradict it.
- Weigh the placements (repo, quiet, stealth): quiet and stealth already keep fr's artifacts off the product branch.

Scope: write the spec only. Do not plan or implement.
- Work in the fr-isolation workspace that fr-brainstorming opens (branch `feat/run-state-ci-cost`).
- Deliver the spec as a draft PR and report its number.
- Put your question round to the operator with your question tool.
- Redact third-party identities.

<!-- fr:journal kind=decision scope=spec id=approach created=2026-11-29T16:14:30+00:00 decided_by=operator -->
### approach · decision · Defer draft PR CI until deliver (request label ci:run), plus a bookkeeping lane after

The operator asked whether GitHub Actions can start CI only on demand while still
requiring green CI before merge. Answered: yes, provided a deferred run leaves the
required check cancelled or missing, never skipped (ci-economy R2). The operator then chose
"Deferred drafts + lane" over: bookkeeping lane only; a state ref beside the PR branch;
run state off the product branch under repo; per-step push off under repo.
Consequence: run state stays on the PR branch; no reader of the cursor moves.

<!-- fr:journal kind=decision scope=spec id=state-ref-namespace created=2026-11-29T16:14:30+00:00 decided_by=operator -->
### state-ref-namespace · decision · No state ref: the namespace question is moot

The operator answered "Not applicable" once deferral was chosen over a state ref.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-11-29T16:14:30+00:00 decided_by=operator -->
### verification · decision · strategy none, live post-merge rows for the GitHub-only behaviour, gate tester

The operator chose the recommended option, the same shape as ci-economy.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-29T16:14:30+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · ci-ok gains actions: write and classify reads the forge from PR code; check token scope and fork handling

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T16:14:30+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · every forge read in classify and request_ci must fail toward running CI, never toward a pass

<!-- fr:journal kind=finding scope=spec id=s-r1 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r1 · finding [open] (reviewer: in scope) · R4: cancelling a run does not stop an always() job, so a deferred ci-ok would fail, not cancel

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r2 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r2 · finding [open] (reviewer: in scope) · R4's 5-minute wait cannot finish inside ci-ok's own 5-minute timeout

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r3 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r3 · finding [open] (reviewer: in scope) · R12: pytest -m own_artifacts inherits addopts' coverage floor and fails

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r4 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r4 · finding [open] (reviewer: in scope) · R8: verify_ci exits 75 even when R7 did nothing, so the wait loop waits on no run

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r5 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r5 · finding [open] (reviewer: in scope) · fr pr settle advises a plain re-run of a deferred head, which defers again

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r6 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r6 · finding [open] (reviewer: in scope) · token permissions disagree across R3, R11, §C and the shape

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r7 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r7 · finding [open] (reviewer: in scope) · quiet: ci.yml cannot read a request_label on fr-config; guard status undecided

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r8 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r8 · finding [open] (reviewer: in scope) · bookkeeping trust search filters by branch, not PR, and names no attempt

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r9 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r9 · finding [open] (reviewer: in scope) · bookkeeping lane skips jobs without saying why each is safe; code_tree's stated limit becomes false

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r10 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r10 · finding [open] (reviewer: in scope) · Design shape leaves out files the Design changes

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r11 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r11 · finding [open] (reviewer: in scope) · Test Plan omits R9, fr pr create, R15 and R16

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r12 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r12 · finding [open] (reviewer: in scope) · R11's carrier is left open; the deferred record's timing is unset

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r13 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r13 · finding [open] (reviewer: in scope) · request_ci failure behaviour at fr push and fr pr create is unstated

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r14 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r14 · finding [open] (reviewer: in scope) · drafts fr opens outside a run would stay deferred forever

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r15 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r15 · finding [open] (reviewer: in scope) · Background claims require ci-ok is active; it is conditional

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r16 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r16 · finding [open] (reviewer: in scope) · ci-ok gains actions: write in every lane while running PR code

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r17 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r17 · finding [open] (reviewer: in scope) · R1 tripwire: tags-only push filters; the stealth repo it cannot read

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r18 created=2026-11-29T16:25:59+00:00 state=open review_scope=in -->
### s-r18 · finding [open] (reviewer: in scope) · Background lists three rejected alternatives; the decision names four

Raised by the independent spec review.

<!-- fr:journal kind=finding scope=spec id=s-r19 created=2026-11-29T16:25:59+00:00 state=open review_scope=out -->
### s-r19 · finding [open] (reviewer: out of scope) · config-change PRs into fr-config, acceptance-report and pinned-clis still run CI on drafts

Raised by the independent spec review.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-29T16:25:59+00:00 -->
### spec-review · review · independent spec review (fr-spec-reviewer): 19 findings, 18 in scope

Findings: s-r1, s-r2, s-r3, s-r4, s-r5, s-r6, s-r7, s-r8, s-r9, s-r10, s-r11, s-r12, s-r13, s-r14, s-r15, s-r16, s-r17, s-r18, s-r19. The decisions approach, state-ref-namespace and verification are honoured.

<!-- fr:journal kind=finding scope=spec id=s-r1-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r1 -->
### s-r1-resolved · finding [fixed] · resolves s-r1: R4: cancelling a run does not stop an always() job, so a deferred ci-ok would fail, not cancel

Fixed: a separate defer job calls force-cancel (skips always()); ci-ok needs defer and is still queued (R4, Background, §A); the live row records the observed conclusion.

<!-- fr:journal kind=finding scope=spec id=s-r2-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r2 -->
### s-r2-resolved · finding [fixed] · resolves s-r2: R4's 5-minute wait cannot finish inside ci-ok's own 5-minute timeout

Fixed: defer waits at most 3 minutes inside its 5-minute timeout, then exits 1 (R4).

<!-- fr:journal kind=finding scope=spec id=s-r3-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r3 -->
### s-r3-resolved · finding [fixed] · resolves s-r3: R12: pytest -m own_artifacts inherits addopts' coverage floor and fails

Fixed: R13 names `uv run pytest -o addopts="--strict-markers" -m own_artifacts --no-cov -n auto`.

<!-- fr:journal kind=finding scope=spec id=s-r4-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r4 -->
### s-r4-resolved · finding [fixed] · resolves s-r4: R8: verify_ci exits 75 even when R7 did nothing, so the wait loop waits on no run

Fixed: R9 returns 75 only when R7 added the label or started a re-run; R7 re-runs any unreplaced cancelled gate run whatever its lane, so it needs no lane record.

<!-- fr:journal kind=finding scope=spec id=s-r5-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r5 -->
### s-r5-resolved · finding [fixed] · resolves s-r5: fr pr settle advises a plain re-run of a deferred head, which defers again

Fixed: settle is a request site (R9), and refusals name the label and fr pr request-ci.

<!-- fr:journal kind=finding scope=spec id=s-r6-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r6 -->
### s-r6-resolved · finding [fixed] · resolves s-r6: token permissions disagree across R3, R11, §C and the shape

Fixed: R17 states classify's read scopes and GH_TOKEN on PR runs and records the reversal; only defer writes.

<!-- fr:journal kind=finding scope=spec id=s-r7-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r7 -->
### s-r7-resolved · finding [fixed] · resolves s-r7: quiet: ci.yml cannot read a request_label on fr-config; guard status undecided

Fixed: R6 makes deferral repo-placement only; fr ignores the key off repo; not a guarded key, because it is never read from a tip.

<!-- fr:journal kind=finding scope=spec id=s-r8-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r8 -->
### s-r8-resolved · finding [fixed] · resolves s-r8: bookkeeping trust search filters by branch, not PR, and names no attempt

Fixed: R11 requires path, pull_requests[].number, head_repository and the latest attempt's ci-ok.

<!-- fr:journal kind=finding scope=spec id=s-r9-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r9 -->
### s-r9-resolved · finding [fixed] · resolves s-r9: bookkeeping lane skips jobs without saying why each is safe; code_tree's stated limit becomes false

Fixed: R13 keeps docs-check and site-build and gives the reason for the rest; R15 rewords the code_tree docstring.

<!-- fr:journal kind=finding scope=spec id=s-r10-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r10 -->
### s-r10-resolved · finding [fixed] · resolves s-r10: Design shape leaves out files the Design changes

Fixed: the shape names the real clients, settle, debt_cmd, the skills and their mirrors, merge-protection.md and the generated CLI tree.

<!-- fr:journal kind=finding scope=spec id=s-r11-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r11 -->
### s-r11-resolved · finding [fixed] · resolves s-r11: Test Plan omits R9, fr pr create, R15 and R16

Fixed: the Test Plan covers request-ci, fr pr create, fr debt, settle, the push/main/merge_group lanes and R18's checks.

<!-- fr:journal kind=finding scope=spec id=s-r12-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r12 -->
### s-r12-resolved · finding [fixed] · resolves s-r12: R11's carrier is left open; the deferred record's timing is unset

Fixed: R12 fixes the carrier (a notice annotation on ci-ok, written before the verdict); a deferred run needs no record.

<!-- fr:journal kind=finding scope=spec id=s-r13-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r13 -->
### s-r13-resolved · finding [fixed] · resolves s-r13: request_ci failure behaviour at fr push and fr pr create is unstated

Fixed: R8 says it warns and goes on, placed after the refusals and the git.push approval; the witness retries.

<!-- fr:journal kind=finding scope=spec id=s-r14-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r14 -->
### s-r14-resolved · finding [fixed] · resolves s-r14: drafts fr opens outside a run would stay deferred forever

Fixed: R8 labels PRs fr opens for no run (fr pr create, fr debt's sweep); R10 says a person's own drafts stay deferred on purpose until ready or request-ci.

<!-- fr:journal kind=finding scope=spec id=s-r15-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r15 -->
### s-r15-resolved · finding [fixed] · resolves s-r15: Background claims require ci-ok is active; it is conditional

Fixed: Background states that it is conditional, that drafts cannot merge, and that ready_for_review starts a real run; turning on require ci-ok is out of scope.

<!-- fr:journal kind=finding scope=spec id=s-r16-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r16 -->
### s-r16-resolved · finding [fixed] · resolves s-r16: ci-ok gains actions: write in every lane while running PR code

Fixed: only defer writes; it runs only in deferred and checks out nothing (R4, R17).

<!-- fr:journal kind=finding scope=spec id=s-r17-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r17 -->
### s-r17-resolved · finding [fixed] · resolves s-r17: R1 tripwire: tags-only push filters; the stealth repo it cannot read

Fixed: R1 decides by GitHub's rule (tags-only does not match; paths ignored) and limits itself to this repo's workflows.

<!-- fr:journal kind=finding scope=spec id=s-r18-resolved created=2026-11-29T16:25:59+00:00 state=fixed resolves=s-r18 -->
### s-r18-resolved · finding [fixed] · resolves s-r18: Background lists three rejected alternatives; the decision names four

Fixed: all four are listed.

<!-- fr:journal kind=finding scope=spec id=s-r19-resolved created=2026-11-29T16:25:59+00:00 state=open resolves=s-r19 out_of_scope=true -->
### s-r19-resolved · finding [out-of-scope] · resolves s-r19: config-change PRs into fr-config, acceptance-report and pinned-clis still run CI on drafts

Out of scope: none is a run-state push; named in Out of scope.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T16:26:00+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  ci-bookkeeping-lane: tester
  ci-deferred-drafts: tester
  ci-request-on-demand: none
  state-pushes-untriggered: none
row_kinds:
  ci-bookkeeping-lane: live
  ci-deferred-drafts: live
  ci-request-on-demand: none
  state-pushes-untriggered: none
run_gate: tester
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-run-state-ci-cost-p2 created=2026-11-29T22:04:30+00:00 -->
### phase-split-2026-11-29-run-state-ci-cost-p2 · decision · ask: the bookkeeping lane (R11-R15) is its own ask, reviewable apart from deferral

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-run-state-ci-cost-p3 created=2026-11-29T22:04:32+00:00 -->
### phase-split-2026-11-29-run-state-ci-cost-p3 · decision · ask: fr's CI request (R6-R10) and its docs (R18) are their own ask, fr-side not workflow-side

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-run-state-ci-cost-p2 created=2026-11-29T22:04:36+00:00 -->
### tier-2026-11-29-run-state-ci-cost-p2 · decision · hard: changes what the merge gate ci-ok trusts; ci_lane.py's code-tree mirror must equal fr.run.code_tree exactly

<!-- fr:journal kind=finding scope=spec id=s-r19-resolved-2 created=2026-11-30T08:56:30+00:00 state=open resolves=s-r19 tracked_by=https://github.com/derio-net/super-fr/issues/1824 -->
### s-r19-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1824] · resolves s-r19: config-change PRs into fr-config, acceptance-report and pinned-clis still run CI on drafts

Filed at deliver as https://github.com/derio-net/super-fr/issues/1824.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-01T07:33:38+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: pre-merge — CI: the R1 tripwire passes over `.github/workflows/` and fails fixtures with an unscoped `push:`, a `branches: ['**']` and a `branches-ignore` that admits `fr`; a tags-only push fixture passes (row `state-pushes-untriggered`).

Reason: pre-merge CI step, green in #1807's own CI

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-01T07:33:48+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: n/a

Step: pre-merge — CI: `ci_lane.py` picks `deferred` for a same-repo draft without the label when `.fr/ci.yaml` declares one, and not for a fork, a labelled draft, a ready PR, a checkout with no request label or a failed forge read; `classify` never picks `deferred` or `bookkeeping` for a push to `main` or `fr-queue/**` or a merge group; `verdict` never passes `deferred`; workflow-shape tests pin the `pull_request` types, every job's permissions (only `defer` writes, and it checks nothing out), `defer`'s `force-cancel` call, its 3-minute wait inside a 5-minute timeout, and `ci-ok`'s `needs` on `defer` (row `ci-deferred-drafts`).

Reason: pre-merge CI step, green in #1807's own CI (corrected: the walk first recorded step 6's live evidence here by mistake)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-12-01T07:34:04+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: n/a

Step: pre-merge — CI: `request_ci` over a fake GhClient adds the label (creating it) and re-runs the run holding an unreplaced cancelled gate check; it leaves a labelled PR with a live gate check alone; it writes nothing under `forge.labels: off`, stealth, quiet or a GitLab remote, printing the label and re-run; `fr push` at `deliver` adds the label after its refusals and before it pushes, and warns and pushes when the label write fails; `fr pr create` labels at `deliver` and for no run, and not for a run before `deliver`; `fr debt`'s sweep PR is labelled; `verify_ci` and `fr pr settle` return pending only when the request changed something, and otherwise refuse, naming the label and `fr pr request-ci`; `fr pr request-ci` prints its report; `.fr/ci.yaml`'s `request_label` and `ci.yml`'s read agree (row `ci-request-on-demand`).

Reason: pre-merge CI step, green in #1807's own CI

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-4 created=2026-12-01T07:34:08+00:00 -->
### test-plan-step-4 · discovery · Test Plan step 4: n/a

Step: pre-merge — CI: `ci_lane.py`'s code tree equals `fr.run.code_tree`'s over a fixture repo; `bookkeeping_run` trusts the newest successful `full`/`light` run of the same PR with an equal recorded tree, and never a `bookkeeping` run, another PR's run, a fork's run, an unreadable annotation or a failed list; `verdict` for `bookkeeping`; workflow shape of `artifact-tests` (its command) and of the annotation written before the verdict (row `ci-bookkeeping-lane`).

Reason: pre-merge CI step, green in #1807's own CI

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-5 created=2026-12-01T07:34:13+00:00 -->
### test-plan-step-5 · discovery · Test Plan step 5: n/a

Step: pre-merge — CI: the skill-sync tripwires pass after the fr-goal and fr-debugging edits, and `fr docs check` passes with `docs/merge-protection.md` covering `ci_lane.py` and `ci.yml` (R18; prose checked by review, not by a row).

Reason: pre-merge CI step, green in #1807's own CI

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-6 created=2026-12-01T07:34:25+00:00 -->
### test-plan-step-6 · discovery · Test Plan step 6: ran

Step: post-merge — operator-driven: on the next batch draft PR, a step push before `deliver` shows `classify` and `defer` and nothing else, `ci-ok` cancelled or absent, and GitHub refuses the merge; record which conclusion GitHub shows.

Evidence: PR #1844 draft push, run 46520369708: only classify+defer ran, no ci-ok

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-7 created=2026-12-01T07:34:38+00:00 -->
### test-plan-step-7 · discovery · Test Plan step 7: ran

Step: post-merge — operator-driven: on the same PR, after `deliver`'s open ran a full CI, the `done` push shows the bookkeeping jobs and a green `ci-ok` naming the full run it trusts.

Evidence: PR #1844 run 46529902339: bookkeeping lane, ci-ok green trusting full run 46521789737

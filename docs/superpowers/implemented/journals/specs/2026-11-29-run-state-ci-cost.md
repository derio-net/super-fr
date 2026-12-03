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

<!-- fr:journal kind=discovery scope=spec id=input-bookkeeping-lane-cost created=2026-11-30T21:36:45+00:00 input=true -->
### input-bookkeeping-lane-cost · discovery · Operator brief: make the bookkeeping lane cheap and safe, and marking a green PR ready free

Verbatim (no third-party identity to redact):

Follow-up to #1807 (spec 2026-11-29-run-state-ci-cost), operator-approved 2026-11-30: make the bookkeeping lane cheap and safe, and make marking a PR ready free when its head is already green. Start a NEW fr-isolation workspace on branch fix/bookkeeping-lane-cost from current origin/main (#1807 is merged); amend the spec rather than writing a new one if that fits the spec rules.

Problem, measured: the bookkeeping lane's artifact-tests job runs `pytest -m own_artifacts` on one 4-worker job with timeout-minutes 20. `own_artifacts` is a module-level mark meant for the --fr-scope fast tier: 296 modules carry it (any module that names REPO_ROOT), about 7,620 tests and 2,390 worker-seconds by .test_durations, including all 156 scenario tests. On #1807's ready_for_review run it stalled near 97% and was cancelled at 20 minutes, failing ci-ok. Only ~71 of those modules even mention docs/superpowers or docs/acceptance, and most of those use the path in a tmp fixture repo. The lane exists for pushes that change only docs/superpowers/** and docs/acceptance/** (the code tree is unchanged), so it should run only what reads THIS checkout's files there.

Operator decisions (do not re-ask):
1. Replace the selection with a NARROW marker (name it, e.g. `reads_records`) for tests that read this checkout's own docs/superpowers/ or docs/acceptance/ files, plus a tripwire like tests/unit/test_tripwire_own_artifacts.py that fails a module which reads those checkout paths without it. The lane runs `-m <marker>` only. Expect a few dozen tests, about a minute. validate-artifacts already does most of the real work; keep it.
2. Structural guard: a unit test that sums the lane's selected tests' durations from .test_durations and fails when they exceed half of the job's timeout-minutes on 4 workers (read the timeout from ci.yml, do not duplicate the number).
3. A per-test timeout on that job (pytest-timeout or equivalent, e.g. 120 s), so a hang fails with the test's name instead of a silent job cancel.
4. In scripts/ci_lane.py classify: a `ready_for_review` event on a head that already has a successful ci-ok from a full or light run of this PR reuses that run (ci-ok names it, like the landed lane) instead of running any lane again. A deferred draft with no green run still gets its real run when marked ready.
Also finish naming the test that hung (your repro), and say in the PR whether the new selection still includes it.

Update the acceptance rows (ci-bookkeeping-lane and any new ones) in the same PR, add a change fragment, keep docs current (fr docs check). Deliver as one draft PR and tell me its number; do not merge, the coordinating session lands it through the merge queue.

<!-- fr:journal kind=decision scope=spec id=d-amend-spec created=2026-11-30T21:36:45+00:00 decided_by=operator -->
### d-amend-spec · decision · Amend spec 2026-11-29-run-state-ci-cost (R13, R14, R15 reworded; R19-R23 added) rather than a new spec

The operator asked to amend when the spec rules allow. They do: a requirement the spec does not state is a spec defect, fixed in the spec, and the rows that change (ci-bookkeeping-lane) belong to this spec's feature. This run's plan adds a second row to the spec's Implementation Plans table, so `fr archive`'s spec sweep keeps the spec live until this plan is archived too, whichever close-out runs first. decider: agent (operator's stated preference); rule: fr-goal §1, spec-is-the-contract.

<!-- fr:journal kind=decision scope=spec id=d-tripwire-runtime-audit created=2026-11-30T21:36:45+00:00 decided_by=operator -->
### d-tripwire-runtime-audit · decision · The reads_records tripwire is a runtime audit hook in tests/conftest.py (operator, round 1 q1)

Answer: Runtime audit (recommended). An audit hook on open/os.listdir/os.scandir errors an unmarked test at teardown; it runs in every session, so the full lane enforces it. decider: operator.

<!-- fr:journal kind=decision scope=spec id=d-slow-readers-override created=2026-11-30T21:36:45+00:00 decided_by=operator -->
### d-slow-readers-override · decision · The two slow record readers get reads_records plus a per-test timeout override (operator, round 1 q2)

Answer: Mark + per-test override (recommended). test_validate_artifacts' own-artifacts test and test_dispatch_lint_corpus's corpus test carry @pytest.mark.timeout; the job default stays 120 s. decider: operator.

<!-- fr:journal kind=decision scope=spec id=d-reuse-rule created=2026-11-30T21:36:45+00:00 decided_by=operator -->
### d-reuse-rule · decision · Reuse needs the same head sha and merge code tree as a green full/light run, on any PR event (operator, round 1 q3)

Answer: Same head and merge tree, any PR event (recommended). New lane `reused`; a moved base gives a new merge tree and the normal lanes. decider: operator.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-30T21:36:45+00:00 decided_by=operator -->
### d-verification · decision · Verification: strategy none, gate tester; ci-ready-reuse is a live post-merge row (operator, round 1 q4)

Answer: none + tester walk (recommended). decider: operator.

<!-- fr:journal kind=discovery scope=spec id=disc-hang-named created=2026-11-30T21:36:45+00:00 -->
### disc-hang-named · discovery · The bookkeeping stall: the placement-quiet and placement-stealth scenarios, slow under contention, not deadlocked

CI (run 46477961510 attempt 1, artifact-tests): 96% at 18:02:56, 97% at 18:06:48, then no progress line (under 72 tests) until the 20-minute cancel at 18:12:09; at the kill one worker held a bash -> bash -> fr chain. Locally, the 156 `own_artifacts and scenario` tests alone passed in 13.5 min (placement_stealth 382 s, placement_quiet 232 s). The full `-m own_artifacts` selection on 4 workers with pytest-timeout 600 s failed exactly three: test_scenarios.py::test_placement_quiet and ::test_placement_stealth (each waiting on its scenario subprocess, past 600 s; 92-136 s on a CI shard) and test_dispatch_lint_corpus's corpus test (slow, partly the measuring hook's overhead). An audit of that run found 25 record-reading tests in 14 modules (about 120 worker-seconds); no scenario test is among them, so the new selection excludes both placement scenarios.

<!-- fr:journal kind=lens scope=spec id=lens-security-2 created=2026-11-30T21:36:45+00:00 lens=security step=brainstorm -->
### lens-security-2 · lens · the reused lane lets ci-ok pass on a run it did not execute: the merge gate's trust rule

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-30T21:36:45+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · the audit hook is a tripwire the whole suite runs under; its false negatives and its cost need checking

<!-- fr:journal kind=finding scope=spec id=s2-r1 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r1 · finding [open] (reviewer: in scope) · R23: reuse compares the merge CODE tree, which a base move of records alone leaves equal, so reused skips every records check over a new records combination

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r2 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r2 · finding [open] (reviewer: in scope) · R21's budget at the current 20-minute timeout is 2,400 worker-seconds and would have passed the selection that failed (~2,390)

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r3 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r3 · finding [open] (reviewer: in scope) · R22's cited durations (188 s / 155 s) disagree with .test_durations (66 s / 38 s), which R21 sums; the corpus test is unnamed; the markers act in every session

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r4 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r4 · finding [open] (reviewer: in scope) · R20's audit misses reads at collection time, through scoped fixtures and caches, and depends on test order under xdist and pytest-split

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r5 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r5 · finding [open] (reviewer: in scope) · R20 leaves unstated that an audit hook cannot be removed, and its 'no measurable time' claim contradicts disc-hang-named and has no check

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r6 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r6 · finding [open] (reviewer: in scope) · docs/merge-protection.md still describes artifact-tests as the own_artifacts tests, and neither R18 nor the amendment's Design shape covers the reused lane or the new selection

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r7 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r7 · finding [open] (reviewer: in scope) · Test Plan gaps for R21-R23: merge_group, ci-ok naming the reused run, the two timeout overrides, the five slowest names, validate-artifacts skipped in reused

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r8 created=2026-11-30T21:44:33+00:00 state=open review_scope=in -->
### s2-r8 · finding [open] (reviewer: in scope) · reused (and bookkeeping) can trust an older green run while ignoring a newer red run on identical inputs

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=finding scope=spec id=s2-r9 created=2026-11-30T21:44:33+00:00 state=open review_scope=out -->
### s2-r9 · finding [open] (reviewer: out of scope) · AGENTS.md's CI lanes paragraph names only light, landed and full

See the spec-review return (s2-review); target: spec.

<!-- fr:journal kind=review scope=spec id=s2-review created=2026-11-30T21:44:33+00:00 -->
### s2-review · review · independent spec review (amendment 2026-11-30): 9 findings, 8 in scope

Reviewer checked the amendment (R12-R15, R18-R23, design shape, Design E, Verification, Test Plan) against the 2026-11-30 decisions and the code (scripts/ci_lane.py, ci.yml, pyproject.toml, tests/conftest.py, the tripwire, .test_durations, fold.py, merge-protection.md). Findings s2-r1..s2-r8 in scope, s2-r9 out. Trust rule: with an identical head sha, ci.yml, ci_lane.py and the head's records are byte-identical to the trusted run's; the only way to a green ci-ok without testing the merged inputs was a base moved by records alone (s2-r1), now closed.

<!-- fr:journal kind=finding scope=spec id=s2-r1-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r1 -->
### s2-r1-resolved · finding [fixed] · resolves s2-r1: R23: reuse compares the merge CODE tree, which a base move of records alone leaves equal, so reused skips every records check over a new records combination

Spec amended: R12's notice gains a third token, the merge commit's full tree; R23 requires the identical head sha AND the identical full merge tree, so a base moved by records alone gives no reuse; a two-token notice is trusted for bookkeeping only. Design E, the picture and the Test Plan say the same.

<!-- fr:journal kind=finding scope=spec id=s2-r2-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r2 -->
### s2-r2-resolved · finding [fixed] · resolves s2-r2: R21's budget at the current 20-minute timeout is 2,400 worker-seconds and would have passed the selection that failed (~2,390)

Spec amended: artifact-tests' timeout-minutes drops to 10 (R13), so R21's budget is 1,200 worker-seconds and the old ~2,390 selection fails it; R21 names the collection mechanism (a --collect-only subprocess with addopts replaced, so scenario-marked readers count).

<!-- fr:journal kind=finding scope=spec id=s2-r3-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r3 -->
### s2-r3-resolved · finding [fixed] · resolves s2-r3: R22's cited durations (188 s / 155 s) disagree with .test_durations (66 s / 38 s), which R21 sums; the corpus test is unnamed; the markers act in every session

Spec amended: R21 states it trusts .test_durations and why the half covers the measured 2.8-4x slowdown; R22 names both tests by node id with recorded and shard figures, uses reads_records(timeout=300), and conftest turns that into a timeout mark only in a session that passes --timeout, so no other job or local run gets a per-test limit.

<!-- fr:journal kind=finding scope=spec id=s2-r4-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r4 -->
### s2-r4-resolved · finding [fixed] · resolves s2-r4: R20's audit misses reads at collection time, through scoped fixtures and caches, and depends on test order under xdist and pytest-split

Spec amended: R20 charges collection-time reads to every item of the module, realpaths both sides, and states the cached-fixture/process-cache limit (charged to the first test in a worker, so the failing test can differ between shards) beside the subprocess limit. Flagging subprocess cwd was considered and not taken: most tests run git in the checkout, and a records reader through fr's API also opens working-tree files in process, which the hook sees.

<!-- fr:journal kind=finding scope=spec id=s2-r5-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r5 -->
### s2-r5-resolved · finding [fixed] · resolves s2-r5: R20 leaves unstated that an audit hook cannot be removed, and its 'no measurable time' claim contradicts disc-hang-named and has no check

Spec amended: one hook per process behind a module-level guard; the hook's tests use runpytest_subprocess; the 'no measurable time' claim is replaced by its stated cost and a measured comparison of the full lane's shard durations with and without the hook, recorded in the PR (above 5% is a finding).

<!-- fr:journal kind=finding scope=spec id=s2-r6-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r6 -->
### s2-r6-resolved · finding [fixed] · resolves s2-r6: docs/merge-protection.md still describes artifact-tests as the own_artifacts tests, and neither R18 nor the amendment's Design shape covers the reused lane or the new selection

Spec amended: R18 now requires docs/merge-protection.md and ci.yml's lane comments to state the reads_records selection and audit, the per-test timeout and the reused lane's trust rule; the Design shape lists merge-protection.md, code_tree.py's docstring and uv.lock.

<!-- fr:journal kind=finding scope=spec id=s2-r7-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r7 -->
### s2-r7-resolved · finding [fixed] · resolves s2-r7: Test Plan gaps for R21-R23: merge_group, ci-ok naming the reused run, the two timeout overrides, the five slowest names, validate-artifacts skipped in reused

Spec amended: the Test Plan covers merge_group, ci-ok naming the reused run (unit), the two timeout overrides, the budget guard's failure message, validate-artifacts skipped in reused, the records-only base move and the two-token notice.

<!-- fr:journal kind=finding scope=spec id=s2-r8-resolved created=2026-11-30T21:44:33+00:00 state=fixed resolves=s2-r8 -->
### s2-r8-resolved · finding [fixed] · resolves s2-r8: reused (and bookkeeping) can trust an older green run while ignoring a newer red run on identical inputs

Spec amended: R23 requires that the newest completed ci.yml pull_request run of the PR on the same head sha and full merge tree be the green one, so a newer red run on identical inputs is never masked; bookkeeping's older behaviour is unchanged (out of this amendment).

<!-- fr:journal kind=finding scope=spec id=s2-r9-resolved created=2026-11-30T21:44:33+00:00 state=open resolves=s2-r9 out_of_scope=true -->
### s2-r9-resolved · finding [out-of-scope] · resolves s2-r9: AGENTS.md's CI lanes paragraph names only light, landed and full

AGENTS.md's CI lanes paragraph already omitted deferred and bookkeeping after PR 1807 merged; this amendment did not cause the gap. Filed at deliver.

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-30-bookkeeping-lane-cost-p1 created=2026-11-30T21:46:15+00:00 -->
### tier-2026-11-30-bookkeeping-lane-cost-p1 · decision · hard: the phase changes what ci-ok trusts (the reused lane, R23) and installs an audit hook every test session runs under (R20)

<!-- fr:journal kind=finding scope=spec id=s2-r9-resolved-2 created=2026-12-01T10:20:55+00:00 state=open resolves=s2-r9 tracked_by=https://github.com/derio-net/super-fr/issues/1875 -->
### s2-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1875] · resolves s2-r9: AGENTS.md's CI lanes paragraph names only light, landed and full

Filed at deliver as https://github.com/derio-net/super-fr/issues/1875.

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

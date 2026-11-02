<!-- fr:journal-schema=5 -->
# Journal: 2026-11-01-ci-speed

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-01T18:16:51+00:00 input=true -->
### brief · discovery · Operator brief (via the wave-coordinator's goal file ~/.cache/fr/coord/goals/ci-speed/brief.md)

Goal: make super-fr's CI and release (much) faster.
The problem (operator, 2026-11-01): the super-fr Release workflow and several CI flows take more than 13 minutes on GitHub Actions. Find where the time goes and ship changes that make them much faster, without weakening any gate.
Start with measurement, not guesses: real timings with gh (last ~30 runs per workflow, per-job and per-step durations; rank by wall clock and critical path; separate queue from run time). Read the CI time-budget watcher (ci-budget.yml, scripts/ci_budget.py, .github/ci-budget.yaml, 240s default) and its open issues; the sharded test job (pytest-split x4, .test_durations — stale?); release.yml + scripts/release.py's whole-suite staged run (spec 2026-09-26-version-bump-churn, gh#854); acceptance-report.yml, the 3.11/3.14 matrices, coverage/ci-ok. Related issues #1238, #1225, #1260. Usual suspects to prove with numbers: dependency install/cache misses, duplicated work across jobs, slow tests and subprocess/git-heavy tests, serial steps that could be parallel, needs: that aren't needed, the staged release suite re-running what the merge commit's CI proved for an identical tree.
Constraints: no local full suites (Mac oversubscribed); only targeted tests via ~/.cache/fr/coord/testslot.sh. Never weaken a gate; a faster equivalent proof (e.g. reuse for an identical tree hash) is fine if the spec argues the equivalence and a test pins it. New/renamed workflow files registered with the CI budget watcher. fr-goal's normal pipeline, one question round asked in this pane; PR stays draft; change fragment for scripts/ or packages/ changes; never edit versions. Test Plan steps carry a cost line (#1260); the live proof is the next real CI/release runs ("walked on first real use") with before/after timings. Parallel goal runs active (#1242 migration gate, gate backfill, #1273 ops gate): stay out of their files. Report to the coordinator's status.log.

<!-- fr:journal kind=decision scope=spec id=q1-long-tail-fix created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q1-long-tail-fix · decision · Long-tail test: libyaml helper in fr (operator: option 1)

Q (round 1, 1/7): the 418s corpus test spends 98% re-parsing matrix.yaml with pure-Python PyYAML. Options: libyaml helper routed through every fr artifact read + parse once (recommended); matrix-only libyaml; test-only cache.
A: "1 but what is the expected saving? Maybe splitting the matrix into areas would improve the parsing speed further?"
Answered inline: measured pure 4.6s vs C 0.254s on the real matrix (18x); expected test 418s -> <30s on CI. Matrix split not recommended (whole parse ~0.25s with libyaml; split is an artifact shape change in every consumer). decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=q1-scope-narrowed created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q1-scope-narrowed · decision · Helper ships with the matrix path; the other 104 safe_load sites go to a follow-up issue

Option 1 named routing every fr artifact read. The brief requires staying out of three parallel goal runs' files, and the 104 sites span 71 files including theirs. The operator's own note (answer to Q4) asks to "open an issue to standardize that handling" once the optimization is done. So: fr.yamlio + parse_matrix (+ memo) ship here; the standardization and its tripwire are the follow-up issue (spec §3.F.1). Rule: brief constraint 'stay out of their files'.

<!-- fr:journal kind=decision scope=spec id=q2-durations created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q2-durations · decision · Shard weights: CI-derived, self-healing (operator: recommended)

Q (round 1, 2/7). A: CI-derived, self-healing — one plan artifact per run, cache saved from main's CI, split-check guard, committed file as fallback. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=q3-shards created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q3-shards · decision · 6 shards per Python leg (operator: recommended)

Q (round 1, 3/7). A: 6 per leg. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=q4-coverage-leg created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q4-coverage-leg · decision · Coverage gate moves to the 3.14 leg (operator: option 1, plus all-clients note)

Q (round 1, 4/7). A: "1 but also this should be an optimization for all clients that use super-fr's matrix.yaml, not only super-fr. Once it's done, open an issue to standardize that handling."
Read as: coverage moves to 3.14; the matrix-parse speed-up is a product change in fr (all consumer repos get it), and a follow-up issue standardizes YAML handling (spec §3.F.1). decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=q5-release created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q5-release · decision · Release: shard the staged suite (operator: recommended)

Q (round 1, 5/7). A: prepare -> 6-shard test on the exact staged commit -> publish. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=q6-race created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q6-race · decision · Race: stop as superseded; explore merge queues (operator: option 1 + research request)

Q (round 1, 6/7). A: "1. but also, GitHub supports Merge Queues, I want to explore how we can best use them, maybe there is a better method hidden there. Search and ask mee". Triggered round 2 after reading docs/merge-protection.md, the live ruleset (deletion + non_fast_forward only, no bypass, no FR_AUTOMATION_APP_ID) and GitHub's merge-queue docs. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=q7-verification created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### q7-verification · decision · Verification: candidate + gate tester (operator: recommended)

Q (round 1, 7/7). A: run strategy candidate; release rows live, walked on first real use (an RC cut counts); gate tester. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=r2-q1-queue-scope created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### r2-q1-queue-scope · decision · Merge queue: design issue extending #1238, not in this goal (operator: recommended)

Q (round 2, 1/2). A: design issue — release rides the queue (#1238 A), app-token release PR, staging, wave-driver queue path. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=r2-q2-pr-vs-queue created=2026-11-01T18:16:51+00:00 decided_by=operator -->
### r2-q2-pr-vs-queue · decision · Light-PR / full-queue CI split: decided in the queue issue (operator: recommended)

Q (round 2, 2/2). A: PR CI keeps the full matrix now; the split goes in the design issue. decided_by: operator.

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-11-01T18:17:12+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: operator-request. Round 1 Q6's answer asked to research GitHub merge queues and ask again ('Search and ask me'); round 2 asked the queue scope and the PR-vs-queue CI split.

<!-- fr:journal kind=finding scope=spec id=sr-1 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-1 · finding [open] (reviewer: in scope) · Existing release-script tests pin the recompute loop the spec removes; spec claimed R11 pinned by them unchanged

test_release_script.py:322/:344/:594 pin recompute + EXIT_RACE; spec §3.D said R11 is pinned by them unchanged.

<!-- fr:journal kind=finding scope=spec id=sr-2 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-2 · finding [open] (reviewer: in scope) · R14's 600s budget breaks test_release_workflow's >=900 pin; single-job tripwires miss the new jobs

test_release_workflow.py:138 asserts >=900; :74-127 use next() over flattened steps, so they check only the first checkout.

<!-- fr:journal kind=finding scope=spec id=sr-3 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-3 · finding [open] (reviewer: in scope) · R9 'no forge token' not met by contents: read alone

A contents: read job still has GITHUB_TOKEN, and checkout persists it into .git/config unless told not to.

<!-- fr:journal kind=finding scope=spec id=sr-4 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-4 · finding [open] (reviewer: in scope) · A superseded --version dispatch silently drops the override; superseded rule stated too broadly

Today the override survives retries; the new design exited 0 and the next push-run has no override. Also only a race result is superseded, never a protection refusal; concurrency keeps one pending run.

<!-- fr:journal kind=finding scope=spec id=sr-5 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-5 · finding [open] (reviewer: in scope) · Release split-check has no collect job, no durations source, no timeouts

§D referenced a check with no collect or plan step; R12 bounds were incomplete.

<!-- fr:journal kind=finding scope=spec id=sr-6 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-6 · finding [open] (reviewer: in scope) · Release shards see a different origin/main; publish never gets the staged commit

A fresh checkout's origin/main may be past the base; push/finish act on HEAD and the working tree.

<!-- fr:journal kind=finding scope=spec id=sr-7 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-7 · finding [open] (reviewer: in scope) · Shard and collect commands under-specified

Bare collect ran under default addopts; least_duration dropped; the single --durations-path was contradictory; workers also register the writer.

<!-- fr:journal kind=finding scope=spec id=sr-8 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-8 · finding [open] (reviewer: in scope) · Coverage-leg pin selects the first upload step (now the junit upload)

test_ci_python_floor.py:63-67 uses next(); the measurement commit's junit upload came first (red on this branch only, not main).

<!-- fr:journal kind=finding scope=spec id=sr-9 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-9 · finding [open] (reviewer: in scope) · Wrong reason given for keeping _StrictLoader pure-Python

CSafeLoader = CParser + SafeConstructor, so overriding construct_mapping works.

<!-- fr:journal kind=finding scope=spec id=sr-10 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-10 · finding [open] (reviewer: in scope) · R2's shared 'immutable' Matrix still has a mutable dict on Row.levels

frozen=True blocks reassignment but not item mutation of Row.levels (model.py:232).

<!-- fr:journal kind=finding scope=spec id=sr-11 created=2026-11-01T18:27:44+00:00 state=open review_scope=in -->
### sr-11 · finding [open] (reviewer: in scope) · Factual slips about the code

wall_clock is a span, not a sum; run_once line numbers; prepare is steps 1-3; --dry-run is compute-only; the job count is 25.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-01T18:27:44+00:00 -->
### spec-review-1 · review · independent spec review: 11 findings

Reviewer (fr-spec-reviewer, separate context) checked the journal decisions (all honoured), codebase reality for every named file/helper/test with file:line, and internal consistency, including the three equivalence arguments. Findings raised: sr-1..sr-11, all in scope. No gate weakening found beyond the operator-decided coverage-leg move.

<!-- fr:journal kind=finding scope=spec id=sr-1-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-1 -->
### sr-1-resolved · finding [fixed] · resolves sr-1: Existing release-script tests pin the recompute loop the spec removes; spec claimed R11 pinned by them unchanged

§E2 names the three race tests as rewritten to the superseded outcome, plus new per-subcommand cases (prepare/materialise/test-shard/publish); §D lists EXIT_RACE, docstring step 5 and the loop as removed.

<!-- fr:journal kind=finding scope=spec id=sr-2-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-2 -->
### sr-2-resolved · finding [fixed] · resolves sr-2: R14's 600s budget breaks test_release_workflow's >=900 pin; single-job tripwires miss the new jobs

§E2: budget pin moves to >=600 with rationale; checkout/token assertions become per-job (persist-credentials false everywhere; collect/test have no app token, no token env, contents: read).

<!-- fr:journal kind=finding scope=spec id=sr-3-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-3 -->
### sr-3-resolved · finding [fixed] · resolves sr-3: R9 'no forge token' not met by contents: read alone

R9 reworded (no forge token in env, no write-capable token reachable from checkout); §D: persist-credentials false on collect/test checkouts, suite through _credential_free_env().

<!-- fr:journal kind=finding scope=spec id=sr-4-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-4 -->
### sr-4-resolved · finding [fixed] · resolves sr-4: A superseded --version dispatch silently drops the override; superseded rule stated too broadly

R10 and §D.5: override runs exit non-zero with the re-dispatch command; only a race (or a moved base) is superseded and a protection refusal raises as today; the concurrency wording is corrected; pushes that start no run are caught by the daily cron.

<!-- fr:journal kind=finding scope=spec id=sr-5-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-5 -->
### sr-5-resolved · finding [fixed] · resolves sr-5: Release split-check has no collect job, no durations source, no timeouts

§D lists all six release jobs: prepare also emits durations, collect on the staged sha, test x6, split-check, publish, each with a timeout; §B gives timeouts for plan/test/collect/split-check; R5 covers the release's single leg.

<!-- fr:journal kind=finding scope=spec id=sr-6-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-6 -->
### sr-6-resolved · finding [fixed] · resolves sr-6: Release shards see a different origin/main; publish never gets the staged commit

§D: release.py materialise fetches the bundle, verifies the staged sha against the plan and pins refs/remotes/origin/main to the base sha in collect/test; publish materialises before push/finish.

<!-- fr:journal kind=finding scope=spec id=sr-7-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-7 -->
### sr-7-resolved · finding [fixed] · resolves sr-7: Shard and collect commands under-specified

§B writes the exact single invocation (copy plan, then one --durations-path, least_duration kept, addopts cleared the same way for collect), states how -q summary lines are dropped, and requires phase 1 to check and pin that the controller's file is the uploaded one.

<!-- fr:journal kind=finding scope=spec id=sr-8-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-8 -->
### sr-8-resolved · finding [fixed] · resolves sr-8: Coverage-leg pin selects the first upload step (now the junit upload)

§E2: the rewritten pin selects by with.name prefix coverage-shard- and asserts --no-cov on the 3.11 leg's pytest step; the measurement step is replaced by the durations output.

<!-- fr:journal kind=finding scope=spec id=sr-9-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-9 -->
### sr-9-resolved · finding [fixed] · resolves sr-9: Wrong reason given for keeping _StrictLoader pure-Python

§A restates it as a choice (not a hot path, a parallel-run file); moving it is added to follow-up §F.1.

<!-- fr:journal kind=finding scope=spec id=sr-10-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-10 -->
### sr-10-resolved · finding [fixed] · resolves sr-10: R2's shared 'immutable' Matrix still has a mutable dict on Row.levels

R2 reworded (no caller can change another's result); §A: parse_matrix returns cached.model_copy(deep=True), so nothing mutable is shared.

<!-- fr:journal kind=finding scope=spec id=sr-11-resolved created=2026-11-01T18:27:44+00:00 state=fixed resolves=sr-11 -->
### sr-11-resolved · finding [fixed] · resolves sr-11: Factual slips about the code

All corrected in §2.5, §D, §E and §4.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-01T18:27:47+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  ci-budget-watcher-files-breach: tester
  ci-coverage-newest-leg: none
  ci-shards-complete: none
  matrix-parse-libyaml: none
  release-staged-suite-sharded: tester
  release-superseded-not-retried: tester
row_kinds:
  ci-budget-watcher-files-breach: live
  ci-coverage-newest-leg: none
  ci-shards-complete: none
  matrix-parse-libyaml: none
  release-staged-suite-sharded: live
  release-superseded-not-retried: live
run_gate: tester
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-01-ci-speed-p2 created=2026-11-01T18:30:48+00:00 -->
### phase-split-2026-11-01-ci-speed-p2 · decision · ask: CI layout (R4-R7, R13, R14) is its own reviewable ask — workflow graph + split-check gate + watcher fix

Independent of the matrix parse fix; reviewable as one CI diff.

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-01-ci-speed-p3 created=2026-11-01T18:30:53+00:00 -->
### phase-split-2026-11-01-ci-speed-p3 · decision · ask: sharded release (R8-R12) is its own ask, and tier: hard where phases 1-2 are standard

release.py + release.yml job graph; separate review of the gate every release relies on.

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-01-ci-speed-p3 created=2026-11-01T18:30:58+00:00 -->
### tier-2026-11-01-ci-speed-p3 · decision · hard: changes the release gate's mechanics (staged-tree proof across jobs, token reach, superseded semantics) that every release relies on

Spec-review found 4 of 11 findings in this area (sr-1, sr-3, sr-4, sr-6).

<!-- fr:journal kind=owed scope=spec id=test-plan-step-1 created=2026-11-02T05:13:35+00:00 -->
### test-plan-step-1 · owed · Test Plan step 1 owed

what: **First real release after merge** (cost: none — walked on first real use). The release run that the merge triggers (an RC while `gate:tester` holds) shows `prepare` → 6 `test` shards → `split-check` → `publish`, and the tag and GitHub Release exist. Record its wall clock beside the 600–1000 s baseline with `fr acceptance set-status --walk … --status walked`.
why: First real Release run after merge (41389896526) ran prepare -> collect + 6 green test shards -> split-check, but split-check FAILED (shard nodeids carried a checkout prefix from a two-token --durations-path) and publish was skipped: no tag, no release. Fix in draft PR #1304; the walk is the Release run after #1304 merges.
how: fr journal resolve --scope spec --slug 2026-11-01-ci-speed --id test-plan-step-1 --state fixed --note "<evidence>"
owed_key: spec:2026-11-01-ci-speed#step1

<!-- fr:journal kind=owed scope=spec id=test-plan-step-2 created=2026-11-02T05:13:46+00:00 -->
### test-plan-step-2 · owed · Test Plan step 2 owed

what: **Superseded** (cost: none — walked on first real use). The first time two merges land within a release's test window, the older run's `publish` logs `superseded` and exits green, and the newer run cuts the release.
why: Walked on first real use: needs two merges landing inside one release test window, which has not happened yet (and no release can publish until #1304 merges).
how: fr journal resolve --scope spec --slug 2026-11-01-ci-speed --id test-plan-step-2 --state fixed --note "<evidence>"
owed_key: spec:2026-11-01-ci-speed#step2

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-11-02T05:13:56+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: ran

Step: **Budget watcher** (cost: none). After the merge's CI run, the `CI time budget` workflow's log no longer says `not found … (renamed?)`; a breach opens or updates a `ci-budget` issue.

Evidence: CI time budget runs 41390273335 and 41390297622 after the merge measured ci.yml run 41389896528 and release.yml run 41389896526, both "noop" (within budget); no "not found ... (renamed?)" line in any of the last three watcher logs; no open ci-budget issue.

<!-- fr:journal kind=finding scope=spec id=test-plan-step-1-resolved created=2026-11-02T05:16:29+00:00 state=open resolves=test-plan-step-1 filed_as=derio-net/super-fr#1305 -->
### test-plan-step-1-resolved · finding [filed → derio-net/super-fr#1305] · resolves test-plan-step-1: Test Plan step 1 owed

Filed at archive as derio-net/super-fr#1305; still owed until discharged.

<!-- fr:journal kind=finding scope=spec id=test-plan-step-2-resolved created=2026-11-02T05:16:30+00:00 state=open resolves=test-plan-step-2 filed_as=derio-net/super-fr#1306 -->
### test-plan-step-2-resolved · finding [filed → derio-net/super-fr#1306] · resolves test-plan-step-2: Test Plan step 2 owed

Filed at archive as derio-net/super-fr#1306; still owed until discharged.

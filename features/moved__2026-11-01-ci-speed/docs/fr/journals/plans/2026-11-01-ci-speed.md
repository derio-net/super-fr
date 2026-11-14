<!-- fr:journal-schema=5 -->
# Journal: 2026-11-01-ci-speed

<!-- fr:journal kind=discovery scope=plan id=p1-corpus-duration created=2026-11-01T18:54:48+00:00 phase=1 -->
### p1-corpus-duration · discovery · Local durations of the matrix-heavy tests (oversubscribed host) (phase 1)

test_dispatch_lint_corpus.py::test_the_dispatch_gate_scores_zero_on_this_repos_own_plans took 11.56s locally (second: test_agentic_steps_yields_slug_id_state_and_text 9.04s) in a 415-test targeted run (tests/unit/test_acceptance*.py + corpus + new files; 412 passed, 3 fixture failures in the new cache test fixed afterwards: 15/15 pass). No pre-change baseline taken; CI on the PR is the evidence.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-01T18:54:48+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

RED-only task: it adds tests, there was no production code to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-01T18:54:48+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

The Counter-based duplicate scan went in with the green implementation; nothing left to clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Phase acceptance row matrix-parse-libyaml left not-implemented (phase 1)

matrix.yaml row had levels {} and status not-implemented after the phase.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · Change fragment promised repo-internal, unmeasured CI/release speed (phase 1)

The summary claimed 'CI and release run ~2-3x faster', which is not user-facing and is partly phases 2-3.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Two real-matrix tests each did a full pure-Python parse (phase 1)

test_yamlio's real-matrix equality duplicated test_acceptance_parse_cache's.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Fallback test asserted only loader identity (phase 1)

R1 says 'same Matrix either way', but the reloaded pure loader never parsed anything.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · Invalid-YAML test did not pin the message (phase 1)

pytest.raises(AcceptanceError) with no match; lru_cache never caches exceptions anyway.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · yamlio.safe_load returned Any instead of the spec's object (phase 1)

Any leaks unchecked use to future call sites under --strict.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-11-01T19:02:01+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · parse_matrix docstring cited R1 for memoization (phase 1)

Memoization is R2.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-11-01T19:02:01+00:00 phase=1 -->
### p1-review · review · phase 1 code review: 7 findings, all in scope, all fixed (phase 1)

Dispatched read-only reviewer (separate context) reviewed git diff 8a5b3e3cc..94f0de6c1 against spec §3.A/R1-R3 and plan 01.yaml. It confirmed R1-R3 and behavioural equivalence, measured a cache miss at 0.18s and a hit at 0.010s against 1.5s for a pure parse, and found mypy --strict clean. Raised p1-r1..p1-r7; each was verified against the code and fixed in commit after 94f0de6c1 (targeted tests 19 passed via testslot).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Phase acceptance row matrix-parse-libyaml left not-implemented (phase 1)

Flipped to ci with unit refs (test_yamlio.py#test_loader_falls_back_without_the_c_loader, test_acceptance_parse_cache.py#test_real_matrix_equals_plain_pyyaml_build) via fr acceptance set-status (commit 0bdbd2cb4).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: Change fragment promised repo-internal, unmeasured CI/release speed (phase 1)

The summary now states the user-facing effect: matrix-reading commands run much faster on large matrices.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Two real-matrix tests each did a full pure-Python parse (phase 1)

Removed test_safe_load_matches_pyyaml_on_the_real_matrix; the parse_matrix real-matrix equality test remains.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Fallback test asserted only loader identity (phase 1)

The fallback test now parses a sample with the reloaded module and compares it to yaml.safe_load.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: Invalid-YAML test did not pin the message (phase 1)

Added match='matrix is not valid YAML', which pins the unchanged error mapping.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: yamlio.safe_load returned Any instead of the spec's object (phase 1)

The return type is now object; parse_matrix still narrows with isinstance, and mypy passes.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-11-01T19:02:01+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: parse_matrix docstring cited R1 for memoization (phase 1)

Docstring corrected to R2.

<!-- fr:journal kind=discovery scope=plan id=p2-xdist-writer created=2026-11-01T19:19:48+00:00 phase=2 -->
### p2-xdist-writer · discovery · pytest-split --store-durations under -n 2 leaves the controller's file (phase 2)

Pinned by tests/integration/test_split_durations_xdist.py (6 tests, 2 groups, -n 2, --clean-durations): each group's file holds exactly that group's tests, the groups are disjoint and their union is the 6 ids. No worker overwrite was observed, so no per-process path was needed.

<!-- fr:journal kind=discovery scope=plan id=p2-cov-matrix-include created=2026-11-01T19:19:48+00:00 phase=2 -->
### p2-cov-matrix-include · discovery · Per-leg cov options ride matrix include entries and reach pytest through env (phase 2)

The 3.11 leg gets cov_args --no-cov and the 3.14 leg "--cov --cov-report=" via matrix.include; the run step reads them as $COV_ARGS (env, not ${{ }} in run). test_ci_shards.py also needed updating (6 shards, addopts, partition over 6 groups), which spec E2 did not list.

<!-- fr:journal kind=discovery scope=plan id=p2-ci-measure created=2026-11-01T19:19:48+00:00 phase=2 -->
### p2-ci-measure · discovery · CI run 41340117422 (first run of the new layout), per-job wall clock (phase 2)

Green. Run span (first job start to last job end) 261 s. Per job seconds: lint 13, typecheck 19, plan 9, collect 30 (py3.14) and 40 (py3.11), test shards py3.11 [170,155,181,189,183,134] and py3.14 [154,206,144,158,206,130] (max 206), split-check 14, coverage 14, ci-ok 2, opencode-plugin-test 68-70. split-check printed `split-check: 13770 tests, 6 shards, complete` for each leg. The plan used the committed .test_durations (no cache entry yet, a first run); the 3.14 shards' files were merged into .test_durations (13770 tests) as the refreshed fallback. Corpus test in CI (py3.14, --durations): test_the_dispatch_gate_scores_zero_on_this_repos_own_plans 7.10 s, test_agentic_steps_yields_slug_id_state_and_text 5.02 s. The shards are unbalanced (130-206 s) because the old fallback predates new tests; the refreshed file and the main-push cache should tighten that.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-01T19:19:48+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

scripts/split_check.py was written minimal (three pure functions, thin CLI) alongside its tests; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-01T19:19:48+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

RED-only task (adds workflow-shape tests); no production code to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-11-01T19:19:48+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

One-argv change plus two config values; nothing to clean.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · split_check.py merge wrote cache/test-durations.json without creating cache/ (phase 2)

cache/ is absent from the checkout and merge never created it, so split-check would go red on every main push and the cache would never be saved; PR runs skip that step.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · No test tied the merge -o path to cache/save and cache/restore (phase 2)

Only the save if/key were pinned.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · split-check hardcoded legs 3.11 3.14 (phase 2)

An added leg's shards would go unchecked silently.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · xdist integration test started from no durations file (phase 2)

It could not show --clean-durations drops the plan's other-group ids.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · test_ci_shards weakened the --group pin (phase 2)

'--group' in run matched anything.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · Stale docstring in test_ci_shards (phase 2)

It still said --cov is re-added in addopts.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=out -->
### p2-r7 · finding [open] (reviewer: out of scope) · Pre-existing CI jobs have no timeout-minutes (phase 2)

coverage/lint/typecheck/... predate this change and R12 covers test jobs only.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-11-01T19:28:03+00:00 phase=2 state=open review_scope=out -->
### p2-r8 · finding [open] (reviewer: out of scope) · change-fragment interpolates github.base_ref into run: (phase 2)

Pre-existing (ci.yml change-fragment job); base_ref is a repo branch name.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-11-01T19:28:03+00:00 phase=2 -->
### p2-review · review · phase 2 code review: 6 in-scope (fixed), 2 out-of-scope (phase 2)

A read-only reviewer was dispatched in a separate context. It reviewed git diff 5c1e979ce..d017dbf9b against spec §3.B/§3.C/§3.E/§E2 and plan 02.yaml, and probed every silent-drop path (skips, xfail, deselection, missing artifacts, worker writer order, ci-ok skipped semantics); the gate is not weakened. Raised p2-r1..p2-r8. The in-scope ones (including the main-push cache-path bug PR CI could not exercise) were verified and fixed, and the targeted tests passed (68 via testslot).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: split_check.py merge wrote cache/test-durations.json without creating cache/ (phase 2)

merge now creates its output's parent dirs; the CLI test writes into a not-yet-existing dir.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: No test tied the merge -o path to cache/save and cache/restore (phase 2)

test_split_check_gates_and_saves_the_cache_only_on_main_pushes asserts merge -o == save.with.path == plan restore.with.path; merge CLI test uses a new dir.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: split-check hardcoded legs 3.11 3.14 (phase 2)

Loop is driven by collect's artifacts; new test_split_check_covers_every_test_leg pins collect matrix == test matrix and no hardcoded legs; set -euo pipefail.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: xdist integration test started from no durations file (phase 2)

Each group is seeded with the whole plan plus a stale id, as CI does; the test asserts the stale id is dropped and the groups partition.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: test_ci_shards weakened the --group pin (phase 2)

The test asserts '--group $SHARD' and env SHARD == '${{ matrix.shard }}'.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: Stale docstring in test_ci_shards (phase 2)

Docstring updated to the per-leg cov_args.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=open resolves=p2-r7 out_of_scope=true -->
### p2-r7-resolved · finding [out-of-scope] · resolves p2-r7: Pre-existing CI jobs have no timeout-minutes (phase 2)

Out of scope: not caused by this change; R12 scopes test and release jobs.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-11-01T19:28:03+00:00 phase=2 state=open resolves=p2-r8 out_of_scope=true -->
### p2-r8-resolved · finding [out-of-scope] · resolves p2-r8: change-fragment interpolates github.base_ref into run: (phase 2)

Out of scope: predates this change and is untouched by it.

<!-- fr:journal kind=decision scope=plan id=p3-publish-token-scope created=2026-11-01T19:51:40+00:00 phase=3 -->
### p3-publish-token-scope · decision · publish gets GH_TOKEN only; the override rides in the plan (phase 3)

Only `prepare` computes what to release, so only it gets FR_RELEASE_STATUS_TOKEN and RELEASE_VERSION. `publish` reads the override from release-plan.json (so a superseded --version run knows to print `re-dispatch: gh workflow run release.yml -f version=<X>`) and gets GH_TOKEN alone, for its push, tag push and `gh release`/`gh issue`. Least privilege per job rather than copying today's one-step env to both.

<!-- fr:journal kind=decision scope=plan id=p3-collect-subcommand created=2026-11-01T19:51:40+00:00 phase=3 -->
### p3-collect-subcommand · decision · release.py gains a `collect` subcommand beside the four planned ones (phase 3)

So the release's collect job runs credential-free through `_credential_free_env()` like test-shard, and so both share one constant, `SHARD_ADDOPTS` (`-o addopts=--strict-markers`), which a test pins on both argvs: split-check only means something when collect and the shards use the same options.

<!-- fr:journal kind=discovery scope=plan id=p3-untracked-before-add created=2026-11-01T19:51:40+00:00 phase=3 -->
### p3-untracked-before-add · discovery · Release-job scratch files must stay out of the checkout until the release commit exists (phase 3)

`make_release_commit` runs `git add -A` and `verify_staged` refuses anything outside the version surfaces, so a durations cache restored into the workspace before `prepare` would refuse every release. The workflow restores the cache only after `release.py prepare` (gated on cut) and keeps the plan, bundle, collected list and shard durations under `runner.temp`.

<!-- fr:journal kind=discovery scope=plan id=p3-red-green created=2026-11-01T19:51:40+00:00 phase=3 -->
### p3-red-green · discovery · Targeted RED and GREEN runs (testslot) (phase 3)

RED: test_release_script.py against the old release.py, 19 failed / 96 passed (every new or rewritten case). GREEN: test_release_script.py, test_release_workflow.py, test_ci_python_floor.py, test_ci_budget.py, 182 passed. Other tests grep-matching release.py/release.yml (test_gate_cmd, test_verification_prerelease, test_release_status, ...) reference the workflow name or prerelease.yml only, not anything changed. The job graph itself is walked on the first real release after merge (Test Plan 1-2).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-01T19:51:40+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

RED-only task (rewrites and adds release.py tests); no production code to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-01T19:51:40+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

RED/GREEN over workflow YAML and its shape tests; the shared materialise/pin logic it needed was deduped in P3.T4 (one materialise() used by the materialise and publish subcommands), nothing further to clean.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · publish rerun after a landed push reported superseded and never tagged (phase 3)

publish compared the tip only with base_sha, so tip == staged_sha after a failed finish read as superseded (exit 0, no tag).

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · No real non-fast-forward push was tested as race then superseded (phase 3)

The rewritten tests hit only the pre-check or monkeypatched push; the override tests asserted 'not in (0, EXIT_FLOOR)'.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · test-shard and collect did not self-check HEAD == staged_sha (phase 3)

They relied on a separate materialise step; collect took no --plan.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · test-shard/collect bypassed the Commands seam (phase 3)

main() wiring (the plan read, the version reaching the probe, a red shard) was untested.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · --dry-run and top-level --version were silently ignored with a subcommand (phase 3)

'--dry-run prepare' staged a commit; '--dry-run publish' pushed.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · RC, floor and gate-unknown outcomes were untested through the job graph (phase 3)

Only the no-subcommand path covered them.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · Least-privilege publish env was unpinned (phase 3)

Nothing asserted that publish lacks FR_RELEASE_STATUS_TOKEN/RELEASE_VERSION.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · Docs overstated 'no token at all' and omitted the cron fallback (phase 3)

The suite jobs hold a read-only GITHUB_TOKEN; [skip ci]/GITHUB_TOKEN pushes start no run.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · AGENTS.md still described a single-process release (phase 3)

The contract doc did not mention the job graph, superseded exit 0 or the --version re-dispatch.

<!-- fr:journal kind=finding scope=plan id=p3-r10 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=out -->
### p3-r10 · finding [open] (reviewer: out of scope) · A gh release create failure after the tag push leaves a tag with no GitHub Release (phase 3)

Every rerun's finish sees the tag and does nothing (release.py finish/tag path).

<!-- fr:journal kind=finding scope=plan id=p3-r11 created=2026-11-01T20:36:25+00:00 phase=3 state=open review_scope=out -->
### p3-r11 · finding [open] (reviewer: out of scope) · Concurrency cancels a pending workflow_dispatch --version run (phase 3)

GitHub keeps one pending run per group; a queued dispatch is dropped when a push run queues behind it.

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-11-01T20:36:25+00:00 phase=3 -->
### p3-review · review · phase 3 adversarial code review: 9 in-scope (fixed), 2 out-of-scope (phase 3)

Read-only reviewer (opus, separate context) reviewed git diff 3b051d5db..b05d3b76f against spec §3.D/§E2, R8-R12 and plan 03.yaml, trying to publish an untested commit, leak a token, skip the shards, or lose an R11 outcome. Commit identity, base pin, version probe, token reach and the if/needs chains held. Raised p3-r1..p3-r11; the in-scope ones were verified (release.py:948-986 read back) and fixed in 827d486e7/c4bc03121; targeted tests 257 passed (log scratchpad/p3-fix-tests.log).

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: publish rerun after a landed push reported superseded and never tagged (phase 3)

publish now runs finish without pushing when origin/main == staged_sha (release.py:983-986), with a test (827d486e7).

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: No real non-fast-forward push was tested as race then superseded (phase 3)

A racing-push seam moves the real bare remote between the check and the real push, which returns race and is superseded (test_a_race_at_the_push_itself_is_superseded); the override cases assert == EXIT_SUPERSEDED.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: test-shard and collect did not self-check HEAD == staged_sha (phase 3)

Both take --plan and call check_materialised (HEAD == staged_sha and origin/main pinned to base_sha, release.py:948); release.yml passes --plan.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: test-shard/collect bypassed the Commands seam (phase 3)

Added Commands.shard and Commands.collect, with tests through main() for each path.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: --dry-run and top-level --version were silently ignored with a subcommand (phase 3)

parser.error refuses --dry-run with any subcommand and --version with any subcommand but prepare, with tests.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: RC, floor and gate-unknown outcomes were untested through the job graph (phase 3)

Added prepare→publish tests: an RC published as a prerelease, a floor mismatch giving EXIT_FLOOR plus an issue, and gate state unknown giving an RC plan.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: Least-privilege publish env was unpinned (phase 3)

A workflow test pins that publish holds only GH_TOKEN and prepare holds GH_TOKEN, FR_RELEASE_STATUS_TOKEN and RELEASE_VERSION.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: Docs overstated 'no token at all' and omitted the cron fallback (phase 3)

release.yml and merge-protection.md reworded (read-only checkout token, never persisted, no forge token in the suite env); the daily-cron fallback is stated.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: AGENTS.md still described a single-process release (phase 3)

AGENTS.md 'Release / version bumping' updated to the job graph and both superseded outcomes.

<!-- fr:journal kind=finding scope=plan id=p3-r10-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=open resolves=p3-r10 out_of_scope=true -->
### p3-r10-resolved · finding [out-of-scope] · resolves p3-r10: A gh release create failure after the tag push leaves a tag with no GitHub Release (phase 3)

Out of scope: predates this change; finish's tag-exists short-circuit is unchanged.

<!-- fr:journal kind=finding scope=plan id=p3-r11-resolved created=2026-11-01T20:36:25+00:00 phase=3 state=open resolves=p3-r11 out_of_scope=true -->
### p3-r11-resolved · finding [out-of-scope] · resolves p3-r11: Concurrency cancels a pending workflow_dispatch --version run (phase 3)

Out of scope: predates this change (same concurrency group as before); the new re-dispatch line covers only an in-progress run.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved-2 created=2026-11-01T20:42:52+00:00 phase=2 state=open resolves=p2-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1288 -->
### p2-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1288] · resolves p2-r7: Pre-existing CI jobs have no timeout-minutes (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1288.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved-2 created=2026-11-01T20:43:04+00:00 phase=2 state=open resolves=p2-r8 tracked_by=https://github.com/derio-net/super-fr/issues/1289 -->
### p2-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1289] · resolves p2-r8: change-fragment interpolates github.base_ref into run: (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1289.

<!-- fr:journal kind=finding scope=plan id=p3-r10-resolved-2 created=2026-11-01T20:43:16+00:00 phase=3 state=open resolves=p3-r10 tracked_by=https://github.com/derio-net/super-fr/issues/1290 -->
### p3-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1290] · resolves p3-r10: A gh release create failure after the tag push leaves a tag with no GitHub Release (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1290.

<!-- fr:journal kind=finding scope=plan id=p3-r11-resolved-2 created=2026-11-01T20:43:28+00:00 phase=3 state=open resolves=p3-r11 tracked_by=https://github.com/derio-net/super-fr/issues/1291 -->
### p3-r11-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1291] · resolves p3-r11: Concurrency cancels a pending workflow_dispatch --version run (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1291.

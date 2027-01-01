<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-ci-reliability

<!-- fr:journal kind=discovery scope=spec id=brief-2354 created=2026-12-31T07:38:08+00:00 input=true -->
### brief-2354 · discovery · Operator brief: issue #2354 and batch ci-reliability

Batch ci-reliability: one run and one PR for all three parts of #2354. Use disposable fixtures, not a live train. Leave the PR draft; do not approve or merge.

CI reliability: refresh shard timings from green queue runs, speed up slow integration tests and distinguish timeouts from test failures

## Why this is one issue

On #2339, [release combination CI](https://github.com/derio-net/super-fr/actions/runs/52734142137) and the [retest](https://github.com/derio-net/super-fr/actions/runs/52742169137) each exhausted two attempts. Six shard jobs reported “The job has exceeded the maximum execution time of 20m0s”. The queue ejected the PR and handed it back as failed. Moving from seven shards to ten gave the [revised PR](https://github.com/derio-net/super-fr/actions/runs/52752051283) a green run (8m46s–15m05s per shard), but did not solve why a slow shard repeatedly stalls delivery. Address the distribution of work, the cost of the longest tests and the queue response together.

## Required changes

1. **Refresh balancing data from successful queue runs.** The Dec 30 plan restored `test-durations-51657442147`, created Dec 24. The workflow saves only on a full main push; a landed lane reuses the train’s proof and skips this job. Make complete, validated timings from successful queue CI available to later PR and train plans, including across GitHub cache branch boundaries. Prove a later plan actually consumes them. Keep one immutable timing input for every shard in a run, a good fallback on absent or invalid data, and prevent incomplete, failed, untrusted or older runs from replacing fresh data. Report source and age. Do not rerun the suite on main just to harvest timings.
2. **Profile and optimize the slowest integration tests.** Start with `test_fr_branch_convert_real_copy` (512.47s on that green PR), `test_placement_stealth` (242.51s), `test_cutover_rehearsal` (184.72s) and `test_placement_quiet` (166.59s). Measure where time goes, reduce redundant work and show comparable before/after timings and impact on the slowest shard. Preserve real conversion, placement, isolation and end-to-end coverage. Do not solve this by dropping tests, relaxing assertions, merely adding runners or raising timeouts.
3. **Distinguish confirmed infrastructure timeouts from test failures in queue recovery.** Use explicit job/step evidence; a cancelled conclusion alone is not proof. For timeout-only failures, retry safely on the unchanged candidate within a bounded budget that survives driver restart. Surface persistent timeouts as an actionable infrastructure hold with run, shard, attempts and next action, not an automatic code-fix handback or release fault. Keep genuine test failures on normal recovery, including mixed failures. Handle cancellation, superseded runs and unreadable evidence conservatively. Never treat a timeout as a pass, duplicate retries or reuse proof for another candidate.

## Acceptance

Demonstrate with fixtures and real CI evidence: fresh queue timings reach a subsequent plan even when the landed lane skips tests; invalid and stale inputs retain the last good plan or fallback; split-check, coverage and ci-ok remain enforced. Report measured performance and coverage for the slowest scenarios. Replay the timeout pattern above, a real assertion failure, mixed outcomes, manual cancellation, exhausted retries, changed candidate and a restart mid-recovery. Only a green proof for the exact landing combination may land. Use disposable fixtures, not a live train, for failure injection.

Related but distinct from #2337 (pre-admission PR evidence), #2351 (dependent checkout) and #2352 (worker budgets). Keep all three changes in this single wave 40 work item.

<!-- fr:journal kind=decision scope=spec id=d-retry-budget created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-retry-budget · decision · Two automatic retries per pull-request head on a confirmed timeout

Question 1. Three runs in all, only the jobs that did not succeed, on the same commit; the count survives a restart and a rebuild.

<!-- fr:journal kind=decision scope=spec id=d-hold-scope created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-hold-scope · decision · Spent retries set only that pull request aside

Question 2. An infrastructure hold keeps the approval and asks for no code fix; the other entries go on. `fr triage queue retry` or a new head brings it back, with a new green run.

<!-- fr:journal kind=decision scope=spec id=d-perf-scope created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-perf-scope · decision · The speed-up may change scenario scripts and fr code

Question 3. Wherever profiling shows repeated work; behaviour and assertions stay the same.

<!-- fr:journal kind=decision scope=spec id=d-perf-bar created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-perf-bar · decision · Real-copy at most half, the other three at least 25% less

Question 4. Same kind of runner before and after. A target that cannot be met without losing coverage is reported with its measurements and put to the operator.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-verification · decision · candidate, plus one live row held by the tester gate

Question 5. The storing job runs only on main, so only a landing can show a later plan reading queue timings.

<!-- fr:journal kind=discovery scope=spec id=baseline-profile created=2026-12-31T07:38:08+00:00 -->
### baseline-profile · discovery · Where the slow scenarios spend their time (macOS host under load, 2026-12-31)

real-copy 1113 s: commit search about 155 s over 5463 commits, two says reads at least 370 s (one read profiled: 10,619 git processes, 168 of 262 s), convert about 306 s. With git_cache.scope and one_reading open, says gives byte-identical output in 106 s unprofiled. placement-quiet 304 s, 295 s of it in about 75 fr calls. fr --version 0.67 s, 0.53 s of it imports.

<!-- fr:journal kind=discovery scope=spec id=timeout-evidence created=2026-12-31T07:38:08+00:00 -->
### timeout-evidence · discovery · What a timed-out shard looks like on the forge

Runs 52734142137 and 52742169137: the shard job concludes cancelled with the annotation "The job has exceeded the maximum execution time of 20m0s"; ci-ok fails. The timed-out shard still uploads its unmodified copy of the plan as durations-shard-N.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-31T07:38:08+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · CI cache and artifact trust, and forge evidence deciding what the merge queue does

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-31T07:38:08+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · The speed-up must not lose coverage or weaken an assertion

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R10 cannot admit a `timed_out` job: it fails the rule's own first clause, and a cancelled job cannot conclude `timed_out`

check: consistency
target: spec
evidence: spec R10; packages/fr/src/fr/checkstate.py:24-25 (FAILED_STATES holds "timed_out"), :28 (SUPERSEDED_STATES = {"cancelled"}), :35-43 verdict_of; packages/fr/src/fr/triage/ci_rerun.py:88-92 (a failing non-gate check means RED)
scope: this change introduces the rule, and as worded it is self-contradictory
R10 says "the only checks that failed are gate checks, and each cancelled job ... either concluded `timed_out` or carries the annotation". `verdict_of("timed_out")` is `fail`. So a job that concluded `timed_out` is a failing non-gate check, and the first clause rejects it. A job whose conclusion is `cancelled` also cannot have "concluded `timed_out`". Reword R10 and the `ci_timeout` rule: the failing checks are gate checks, or non-gate jobs that concluded `timed_out`; every non-gate job that concluded `cancelled` carries the max-execution-time annotation. The scenario should cover both shapes.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · `store-timings` outside ci-ok's needs breaks a pinned workflow invariant the spec never mentions

check: codebase
target: spec
evidence: spec §A "It is not one of `ci-ok`'s needs, and it is `continue-on-error`"; tests/unit/test_ci_shards.py:140-147 (test_ci_ok_needs_every_other_job, ci-hardening §3.D); tests/unit/test_ci_lanes_workflow.py:56; tests/unit/test_ci_lane.py:334-339; tests/unit/test_ci_split_workflow.py:40-45,90-110 (pin the `test-durations-*` restore/save keys and the merge→save→restore path); .github/workflows/ci.yml:615-617; scripts/ci_lane.py:794-830 (verdict)
scope: a design choice of this change against an existing deliberate rule
Three tests hold that ci-ok needs every other job. The spec quietly breaks that rule and does not say which tests change, or why the rule may be dropped. There is an option that keeps the rule and still meets R3. List `store-timings` in ci-ok's needs and make its steps `continue-on-error`, so the job result is `success` and `verdict` passes. Job-level continue-on-error also leaves a red check run on main's commit, which the spec should accept or avoid. Either way, name the invariant decision and the workflow-pinning tests that move.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Where a full run on `main` stores its timings is unspecified, and `seal` sits beside the existing `split_check.py merge`

check: consistency
target: spec
evidence: spec §A "A full run on `main` stores its own timings through the same `accept`" and "`store-timings` runs only in the `landed` lane"; spec R3 "Failing to store timings never turns a landing red"; .github/workflows/ci.yml:295-327 (split-check merges and saves on main; it is in ci-ok's needs); scripts/split_check.py:43 (merge), :60 (merge subparser)
scope: the store path and the merge cutover are part of this change
`store-timings` is landed-only, so the full-`main` store has to live in some other job, most likely `split-check`. The spec does not say which. If it is `split-check`, which ci-ok needs, a failed download or save there turns `main` red, against R3, unless those steps are `continue-on-error`. The Design shape draws `split-check` only as sealing and uploading. `seal` also merges the shard files, which `split_check.py merge` already does. Say whether `merge` is removed (a clean cutover) or reused by `seal`.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The `plan` checkout is shallow, so 'the age of the committed file's last commit' cannot be read

check: codebase
target: spec
evidence: spec §A `choose` "For the committed file the age is that of its last commit"; .github/workflows/ci.yml:176 (plan's actions/checkout has no fetch-depth, so depth 1)
scope: a new reporting promise this change makes (R4)
In a depth-1 clone, `git log -1 -- .test_durations` returns the HEAD commit, so every plan would report the committed file as minutes old. That is exactly the stale-data illusion #2354 is about. Give `plan` `fetch-depth: 0`, or a bounded deepen. Alternatively, stamp a date inside `.test_durations` when R5 refreshes it, or read the date through the API. The fixture scenario should pin whichever is chosen.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The per-head retry budget charges entries behind a slot that is itself timing out, and superseded combinations

check: consistency
target: spec
evidence: spec §C Deciding step 2 "Fewer than two retries for this head", R11; packages/fr/src/fr/triage/wave_queue.py:563-588 (Combo.chain holds every entry ahead), :1143-1159 (_reruns re-runs every slot up to the first failing one), :1282-1360 (_decided: rebuild and train end)
scope: the budget rule is new here; unsure how often slots behind time out together, so tagged in
Slot k's combination holds every entry ahead of it. If entry A's tests time out in slot 1, slot 2 (A+B) usually times out too. `_reruns` re-runs both, and step 2 charges both A and B. Once A is held and the train ends, B is rebuilt alone. Its budget is already spent on combinations that contained A, so its first timeout holds it with no retry of its own. A combination rebuilt after `main` moves (a superseded candidate) also keeps charging the head. Pick one rule: charge only the front-most timed-out slot of a train, don't charge a slot while a slot ahead is under a timeout retry, or key the count by head plus the chain ahead. Add the pattern to queue-ci-timeouts.sh.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R19's release-only hold names no lifting verb, no budget key and no replay state, and it resets R53's fault streak

check: consistency
target: spec
evidence: spec R15, R19, §C Record "none for a release-only train, which names its base and version"; packages/fr/src/fr/commands/triage_queue_cmd.py:410-457 (`queue retry`, halts only) vs :474-520 (`queue release --retry` lifts a release block); packages/fr/src/fr/triage/wave_queue.py:659 (`faults = faults + 1 if event.release_fault else 0`), :1122-1141 (_plan_release_train), :1162-1182 (_form_release_train forms again whenever no PR is ready and nothing is blocked)
scope: R19 is this change's requirement
R19 says "until the operator's retry" but does not say which verb. Today a release is lifted by `fr triage queue release --retry`, and R15 names `fr triage queue retry`. A release-only train has no head, so the spec should say what its two retries are counted by (base, version, or both) and whether a moved `main` resets them. Without a Replay field that `_form_release_train` checks, the next pass forms the same train at once. Ending the train with no `release_fault` also resets `faults` to 0. So an infrastructure hold between two at-fault trains silently defeats R53's two-in-a-row block. Say whether that is intended.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Lazy command groups break every reader of `group.commands`: verb resolution, `fr skills`, docs generation, and tests that would pass vacuously

check: codebase
target: spec
evidence: spec §B "`fr.cli` therefore loads a command group's module when that group is used. Help, the command tree, completion, exit codes and the artifact trigger stay as they are"; packages/fr/src/fr/cli.py:125-138 (_FrGroup._command walks `group.commands`), :90-111 (that walk feeds fr_verb → ensure_artifacts_current, unit_projection, running(), notice.notify), :32-33 (side-effect imports that register `run dod`/`run ready` on run_app), :176-207 (add_typer, including the acceptance callback); packages/fr/src/fr/commands/skills_cmd.py:119-125; scripts/sync-readme.py:160-200 (docs tables walk `group.commands.values()`); tests/unit/test_commands_import_alone.py:62-80, test_cli_help_brackets.py:33-39, test_placement_readme.py:24-32, test_unconverted_refusal.py:60-61
scope: feasibility of a change this spec makes; unsure whether the implementer would catch it, so tagged in
With a lazy group, `.commands` lacks every unloaded subgroup. Then `_command` stops at the first token. The trigger's `invoked_verb`, the `run adopt`/`reshape` preview and the placement mode change while every test still passes. `fr skills` and the CLI reference generator would list fewer commands. The tests that walk `.commands` would see a smaller tree and pass vacuously, which is the coverage loss R8 forbids. The spec should name these readers and move them to `list_commands`/`get_command`. It should keep the side-effect registrations and the acceptance callback on the lazy path, and make the tree tests assert that they see the full tree.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R5 is mapped to two different rows

check: consistency
target: spec
evidence: spec ## Verification "ci-timings-handoff: candidate — (R1-R4)" and "ci-slow-scenarios-halved: none — (R5-R9)"; acceptance.yaml row ci-timings-handoff origin lists R5, and row ci-slow-scenarios-halved origin lists only R6-R9
scope: both artifacts are this change's
The spec puts the `.test_durations` refresh (R5) under the slow-scenarios row, while the acceptance fragment puts it under ci-timings-handoff. A fixture scenario cannot show that R5's refresh came from a green queue run. Decide which row owns R5 and make the fragment and the Verification line agree.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The speed target R7 rides on a `verify: none` row that the operator's verification decision does not include

check: decisions
target: spec
evidence: decision d-verification "candidate, plus one live row held by the tester gate"; decision d-perf-bar; spec ## Verification "ci-slow-scenarios-halved: none — ... only GitHub's runners can show it"; acceptance.yaml row ci-slow-scenarios-halved verify: none
scope: unsure whether the operator meant to exclude a none row; tagged in so the choice is visible
The operator chose candidate rows plus one live row. The spec adds a third kind, `none`, for the only measurable bar the operator set (d-perf-bar). Nothing then gates R7 or R8. The PR's own CI already runs on GitHub's runners and uploads `durations-shard-*`. So the medians could be evidence a reviewer or the tester gate checks, as a candidate or tester-held row rather than `none`. Alternatively, record the operator's agreement to `none`.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The baseline table misquotes cutover-rehearsal for run 52752051283

check: consistency
target: spec
evidence: brief-2354 "`test_cutover_rehearsal` (184.72s)" on the green PR run 52752051283; spec §B baseline table Run 1 = 192 for `test_cutover_rehearsal` (the other three Run-1 figures match the brief: 512/243/167)
scope: the spec's own evidence table
For the same run the spec records 192 s where the brief records 184.72 s. The median (141) and the target (106) are unchanged, but R7 rests on these tables being comparable before and after. State the source of each figure (call time from `--durations` vs. setup+call), correct the cell, and use the same measure for the after-run medians.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Running the released read beside the conversion is not isolated: both clones share the bare origin the conversion pushes to

check: codebase
target: spec
evidence: spec §B "Run the released fr's read beside the conversion. They use separate clones and home directories"; tests/scenarios/fr-branch-convert-real-copy.sh:61 (both $WORK and $FRB_TOP/old/copy clone $ORIGIN), :64 (says "$RELEASED" old/copy), :67 (placement convert --yes pushes to $ORIGIN); tests/scenarios/_fr_branch.sh:28-35 (says gives the released fr only its own HOME)
scope: unsure whether 9.2.8's quiet readers fetch origin; if they do, the change makes the test nondeterministic
Today the released read finishes before the conversion pushes. In parallel, a released reader that fetches `origin/fr` can see the branch half-converted or converted, and `before.json` would then describe the wrong state. That fails intermittently, or worse, compares the candidate with itself. Have the released read use its own bare copy, or a clone with no remote, made before the conversion starts. Give the scenario a check that the read saw the pre-conversion tip.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Two asks of the brief are not covered: coverage reporting for the slow scenarios, and superseded runs

check: decisions
target: spec
evidence: brief-2354 Acceptance "Report measured performance and coverage for the slowest scenarios", Required change 3 "Handle cancellation, superseded runs and unreadable evidence conservatively"; spec R6-R8 (timings only; coverage only 'kept'), R16-R17 (manual cancel, unread evidence); spec ## Verification queue-ci-timeout-hold replay list (no superseded run)
scope: the issue's own asks, neither delivered nor declared out of scope
R6 and R7 publish timings, but nothing publishes what the four scenarios cover before and after: assertions run, steps walked, line coverage. Superseded runs get no rule. One case is a timeout retry pending on a combination that a move of `main` rebuilds. Another is a newer run of the same workflow on the same commit (`_unreplaced`, queue_exec.py:1363-1372). Add a requirement and a replay case for each, or list them under Out of scope with a reason.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · R18's 'exact commit' does not match today's merge-ref tree proof, which can land a slot during a timeout retry

check: consistency
target: spec
evidence: spec R18 "A candidate lands only on the proofs that exist today, for its exact commit"; packages/fr/src/fr/triage/queue_exec.py:1544-1556 (a pending slot is made green by `prove`), :1621-1660 (merge_ref_prover proves a lone entry by its PR merge ref's tree)
scope: R18's wording and the retry's pending state are this change's
A slot under a timeout retry reads `pending`. For a lone entry, `prove()` can then turn it green from the PR's own run of the same tree, not of the slot's commit. That is a proof that exists today, but R18's "for its exact commit" excludes it. Say whether a timed-out slot may still be landed by merge-ref trust (today's behaviour for a cancelled re-run). Reword R18 to "only on today's proofs, none of them a timeout".

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The shard upload condition and same-name artifacts on a re-run attempt are left open

check: codebase
target: spec
evidence: spec §A "Shards upload their timings only when they finished"; .github/workflows/ci.yml:278-283 (`if: always()` upload of durations-shard-N), :285-290 (coverage-shard-N, no condition); journal timeout-evidence ("The timed-out shard still uploads its unmodified copy of the plan"); actions/upload-artifact README (`overwrite: false` fails if the name already exists)
scope: this change re-runs timed-out jobs up to twice in one run, which makes the re-run artifact path load-bearing; unsure how GitHub scopes names across attempts, so tagged in
"Finished" is not a workflow condition. The journal shows that `always()` steps run after a timeout, so the spec must name the expression. `if: success()`, or a check of the pytest step's outcome, excludes a timed-out shard. Then say what happens when a re-run attempt uploads `durations-shard-N` or `coverage-shard-N` and an earlier attempt of the same run already left one. Either it fails, it needs `overwrite: true`, or split-check downloads both and `split_check.py check` reports duplicates. No fixture can show this, so the live row or the PR's own retried CI must.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-31T07:58:41+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The Design shape leaves out parts of the Design text

check: consistency
target: spec
evidence: spec ## Design shape vs §D (documentation), §A (full-main store), §B (lazy groups); tests/integration/test_scenarios.py:635-800 (each scenario script has a test function); packages/fr/src/fr/commands/skills_cmd.py:119; scripts/sync-readme.py:160
scope: the shape is this spec's picture of its own change
The shape draws neither section D's pages (wave-driver page, triage skill, AGENTS.md, CLI reference) nor the registration of the two new scenarios in test_scenarios.py. It also omits the `.commands` readers that lazy loading must move and the workflow-pinning tests from s2. Its `split-check` entry does not show the full-`main` store. Add these entries, so the picture matches what §A, §B and §D describe.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-31T07:58:41+00:00 -->
### spec-review-1 · review · independent spec review: 15 findings

Checked: the brief and five operator decisions against R1-R19. §A against ci.yml lanes, cache and artifact scopes, ci-ok needs, permissions and re-runs. R10 against commit_checks/check_annotations and checkstate. §C against replay, train ending, release-only trains, reruns, waits and the retry verb. §B against the scenario scripts, the released fr and cli.py's registration. Internal consistency against acceptance.yaml.
Findings raised: s1-s15 (all in scope).
verified:
- .github/workflows/ci.yml:62-72 — classify holds actions: read and outputs trusted_run
- scripts/ci_lane.py:714-742 — landed_run trusts only a successful push run of ci.yml on fr-queue/ for the exact sha (spec §A Trust holds)
- scripts/ci_lane.py:744-770 — landed lane emits trusted_run
- .github/workflows/ci.yml:170-196 — plan restores `test-durations-` and uploads one durations-plan artifact (retention 1 day)
- .github/workflows/ci.yml:218-292 — ten shards, timeout-minutes 20, durations-shard-N uploaded `if: always()`
- .github/workflows/ci.yml:295-327 — split-check needs test and collect, runs split_check.py check, saves test-durations-<run_id> on main only
- .github/workflows/ci.yml:29-30 — default token contents: read
- packages/fr/src/fr/ghclient.py:638-656 — commit_checks records carry run_id, run_attempt, check_run_id, latest per workflow and name
- packages/fr/src/fr/ghclient.py:658-662 — check_annotations exists; raises UnsupportedForgeOperation without check runs
- packages/fr/src/fr/real_ghrestclient.py:1261-1277 — REST commit_checks (filter=latest) and paged annotations
- packages/fr/src/fr/ghclient.py:679 — rerun_failed_jobs exists
- packages/fr/src/fr/triage/ci_rerun.py:84-117 — rerun_verdict: gate-only failures, cancelled, attempt 1 only
- packages/fr/src/fr/triage/ci_rerun.py:57-61 — "already running" refusal read as started
- packages/fr/src/fr/triage/queue_exec.py:1359-1372 — cancelled checks pending, `_unreplaced`
- packages/fr/src/fr/triage/queue_exec.py:1491-1556 — read_slots asks rerun for a failing slot, bounded by the RERUN wait
- packages/fr/src/fr/triage/queue_exec.py:2330-2338 — queue-rerun writes a queue_wait before asking
- packages/fr/src/fr/triage/queue_facts.py:67-89 — RERUN prefix; check_waits cleared by land or halt
- packages/fr/src/fr/triage/wave_queue.py:540-551 — one continuous record per repo and scope (latest_record)
- packages/fr/src/fr/triage/wave_queue.py:631-727 — replay folds trains, release trains, faults, ejects, builds
- packages/fr/src/fr/triage/wave_queue.py:1282-1360 — R13 one rebuild then eject and train end; R53 retest
- packages/fr/src/fr/triage/wave_queue.py:1559 — STATE_KINDS closed state set
- packages/fr/src/fr/triage/wave_queue.py:109 — queue.check_wait_minutes = 60
- packages/fr/src/fr/triage/model.py:184-185 — JUDGEMENTS_SCHEMA 20 (21 is next)
- packages/fr/src/fr/triage/model.py:1840-1848 — QueueRetryEvent `queue_retry`
- packages/fr/src/fr/triage/model.py:1978-1990 — train_end carries release_fault
- packages/fr/src/fr/commands/triage_queue_cmd.py:410-457 — `fr triage queue retry` acts only on halted queues today
- packages/fr/src/fr/triage/queue_comment.py:64 — per-PR queue comment exists
- packages/fr/src/fr/git_cache.py:81 — git_cache.scope; also present at v9.2.8
- packages/fr/src/fr/artifacts/clean_index.py:346 — one_reading; absent at v9.2.8 (spec's "where it has those caches" holds)
- tests/unit/test_old_layout.py:93 — old_layout.py pinned by hash
- tests/integration/test_scenarios.py:635,724,728,796 — the four named tests
- tests/scenarios/fr-branch-convert-real-copy.sh, _fr_branch_says.py, placement-quiet.sh, placement-stealth.sh, cutover-rehearsal.sh — exist
- packages/fr/src/fr/commands/run_cmd.py:2091,2530; closeout_cmd.py:307 — run advance, run resolve, closeout feature exist
- packages/fr/src/fr/cli.py:76-111 — root group opens git_cache.scope per command
- packages/fr/src/fr/artifacts/trigger.py:100 — READ_ONLY_COMMANDS
- spec ## Test Plan heading is exact; no rollout/after-merge section outside Test Plan and Verification

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-31T07:58:41+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · Crash windows around the retry record, unread evidence, and store failures that must not redden main (spec reviewer)

<!-- fr:journal kind=discovery scope=spec id=draft-pr-waits created=2026-12-31T07:58:41+00:00 -->
### draft-pr-waits · discovery · fr opens this run's draft PR at deliver

The batch brief asks for a draft once the spec is committed. fr pr create refuses before the cursor is at deliver on a schema-2 run, so the branch is pushed now and the draft opens at deliver.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R10 cannot admit a `timed_out` job: it fails the rule's own first clause, and a cancelled job cannot conclude `timed_out`

R10 reworded: jobs concluded timed_out are allowed failures, every cancelled job needs the annotation, at least one timeout.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: `store-timings` outside ci-ok's needs breaks a pinned workflow invariant the spec never mentions

store-timings joins ci-ok's needs; its steps are continue-on-error, so the invariant and R3 both hold. The changed pins are named in the shape.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Where a full run on `main` stores its timings is unspecified, and `seal` sits beside the existing `split_check.py merge`

A full main run stores from split-check through the same accept and save steps, continue-on-error. seal reuses split_check.merge; the merge verb stays for the manual refresh.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The `plan` checkout is shallow, so 'the age of the committed file's last commit' cannot be read

plan checks out the full history.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The per-head retry budget charges entries behind a slot that is itself timing out, and superseded combinations

Only the front-most timed-out slot is retried and counted; the ones behind wait. A rebuild after main moves keeps the count, as the operator chose (d-retry-budget), and the spec now says so.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R19's release-only hold names no lifting verb, no budget key and no replay state, and it resets R53's fault streak

fr triage queue retry lifts it, the count is per version and base, replay keeps the hold, and such an end leaves the fault streak as it was.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Lazy command groups break every reader of `group.commands`: verb resolution, `fr skills`, docs generation, and tests that would pass vacuously

The root group's commands stays a complete mapping that loads an entry on read; its readers are named and the tree tests assert the full list.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R5 is mapped to two different rows

R5 belongs to ci-timings-handoff in both places.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The speed target R7 rides on a `verify: none` row that the operator's verification decision does not include

Kept as none, with the reason stated: a walk runs on the operator's host, while the operator's target (d-perf-bar) is defined on CI runners. The row becomes ci only with run ids and medians in its notes.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The baseline table misquotes cutover-rehearsal for run 52752051283

Both figures are right: 192 s is the timing file's figure with setup and teardown, 184.72 s the call alone. The spec names the source and uses the same one before and after.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Running the released read beside the conversion is not isolated: both clones share the bare origin the conversion pushes to

The released read gets its own bare origin, copied first, and the script checks that it still holds the old tip.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Two asks of the brief are not covered: coverage reporting for the slow scenarios, and superseded runs

R6 publishes what each test checks before and after; R16 states the rule for replaced runs and superseded candidates, and the scenario replays a replaced run.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: R18's 'exact commit' does not match today's merge-ref tree proof, which can land a slot during a timeout retry

R18 names both existing proofs, the merge-ref proof included.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The shard upload condition and same-name artifacts on a re-run attempt are left open

The upload is if: success(). A succeeded shard is not re-run, so one file per shard and run; download-artifact also takes the latest of a name (listArtifacts latest: true).

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-31T07:58:41+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The Design shape leaves out parts of the Design text

The shape now shows them.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-31T07:59:16+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  ci-slow-scenarios-halved: none
  ci-timings-handoff: tester
  ci-timings-live: tester
  queue-ci-timeout-hold: tester
row_kinds:
  ci-slow-scenarios-halved: none
  ci-timings-handoff: candidate
  ci-timings-live: live
  queue-ci-timeout-hold: candidate
run_gate: tester
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-ci-reliability--ci-reliability-p2 created=2026-12-31T08:04:19+00:00 -->
### phase-split-2026-12-batch-ci-reliability--ci-reliability-p2 · decision · ask: phase 2 serves the issue's second ask, the slow integration tests

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-ci-reliability--ci-reliability-p3 created=2026-12-31T08:04:30+00:00 -->
### phase-split-2026-12-batch-ci-reliability--ci-reliability-p3 · decision · ask: phase 3 serves the issue's third ask, timeouts in queue recovery

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-ci-reliability--ci-reliability-p2 created=2026-12-31T08:04:41+00:00 -->
### tier-2026-12-batch-ci-reliability--ci-reliability-p2 · decision · It changes the root command group and shared readers every fr command goes through, with no visible change allowed

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-ci-reliability--ci-reliability-p3 created=2026-12-31T08:07:43+00:00 -->
### tier-2026-12-batch-ci-reliability--ci-reliability-p3 · decision · It changes what the merge queue retries, holds and lands, with crash windows every pass relies on

<!-- fr:journal kind=decision scope=spec id=operator-real-copy-target created=2027-01-01T07:53:01+00:00 decided_by=operator -->
### operator-real-copy-target · decision · The operator accepts 49% less for the real-copy test, 6 s over the 256 s target of R7

R7 sends a missed target to the operator. Three green attempts of CI run 53022663958 (commit 16f5a8fec3) gave the real-copy test 263, 191 and 364 s: median 263 against 256. The other three met theirs: stealth 129 (182), quiet 121 (144), cutover 79 (106). Asked with these figures, offered four more runs or more savings, the operator chose to accept the result.

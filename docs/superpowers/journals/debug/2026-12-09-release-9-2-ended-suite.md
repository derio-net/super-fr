<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-release-9-2-ended-suite

<!-- fr:journal kind=repro scope=debug id=3acbdfac8673 created=2026-12-09T17:17:57+00:00 -->
### 3acbdfac8673 · repro · Release red at 9.2.0-rc.1 on every run since 2026-12-08 (7 runs); reproduced locally by pytest -m '' --fr-ended

Five minor fragments since v9.1.0 make the release compute 9.2.0, cut as -rc.1 while a gate waits; S1's transition ends at every 9.2 release, pre-releases included. Release run 48355605720: 26 failures over six shards (3 on 2026-12-08, growing with each merge). PR CI runs at 9.1.0 (transition open) and no CI job runs --fr-ended, so no PR saw it. Locally --fr-ended reproduces 17 of the 18 names the truncated release log shows.

<!-- fr:journal kind=discovery scope=debug id=clusters created=2026-12-09T17:18:01+00:00 -->
### clusters · discovery · Four clusters, by the old path in play

A: fixtures write docs/superpowers/workflows (opencode-store-v2, cloud-triage-ci-evidence, review-lenses x4 via _lens_fixture.sh). B: fixtures write .devcontainer/fr-profiles.yaml (acceptance-local-status, prerelease-command-shape, fr-ops-seal/-gate-probes/-gate-stage/-status-apply, tester-gate-walk). C: quiet set up by fr settings init --quiet, then 'cannot create the fr worktree: invalid reference: refs/remotes/origin/fr' (placement-quiet, quiet-readers, ops-gate-quiet, test_validate_plans_paths_read). D: stealth settings in the product's .fr/ (test_workflow_available).

<!-- fr:journal kind=root-cause scope=debug id=57cb9fcfd5b3 created=2026-12-09T17:18:06+00:00 -->
### 57cb9fcfd5b3 · root-cause · Product bug: from fr 9.2, fr settings init --quiet creates fr-config but no fr branch, and nothing else creates it, so every quiet command fails

quiet.write_switch creates the orphan fr-config and, only while transition.keeps_old_copy(), calls write_legacy, which was the only code creating the fr branch (it writes the old settings.yaml copy). Past the gate (S1 follow-ups R4: never write the old copy) a freshly quiet repo has no origin/fr; quiet._ensure_linked creates the fr worktree only from origin/fr or a local fr, so fr isolation up / fr run start refuse with 'cannot create the fr worktree ... invalid reference: refs/remotes/origin/fr'. R4 forbids the old COPY, not the branch; the base design keeps fr-config 'beside fr'. Clusters A, B and D are test fixtures still writing pre-9.2 paths (fr only reads those to migrate them).

<!-- fr:journal kind=finding scope=debug id=quiet-fr-branch created=2026-12-09T17:21:35+00:00 state=fixed -->
### quiet-fr-branch · finding [fixed] · Past the gate, creating the quiet switch pushes an empty orphan fr branch (quiet.ensure_memory_branch)

write_switch: when keeps_old_copy() is false and the switch is being created, ensure_memory_branch pushes an empty orphan fr unless origin (as fetched) or the clone already has one; the push tail of write_branch_file is now _publish, shared. No old copy is written (R4 kept). Pinned by test_settings_old_copy_transition.py::test_a_repo_made_quiet_past_the_gate_can_create_its_fr_worktree (red with the production error before the fix) and test_quiet_init_writes_only_fr_config, whose 'no fr branch' assertion (the reason this shipped unseen) now asserts an empty orphan fr.

<!-- fr:journal kind=finding scope=debug id=fixtures-new-paths created=2026-12-09T20:04:04+00:00 state=fixed -->
### fixtures-new-paths · finding [fixed] · Fixtures write fr 9.2's config paths (clusters A, B, C-assertion, D)

A: _lens_fixture.sh, cloud-triage-ci-evidence, opencode-store-v2, review-lenses-accumulate write .fr/workflows/. B: acceptance-local-status, fr-ops-{seal,gate-probes,gate-stage,status-apply}, tester-gate-walk, walk-recording-prints-close, prerelease-command-shape write .fr/profiles.yaml at schema_version 3 (the v1 'backend: gitlab' as forge: {type: gitlab}). C: placement-quiet checks the switch on fr-config:.fr/settings.yaml and that an fr branch exists. D: test_workflow_available uses the shared main-config helper. config-homes and s1-followups keep old paths deliberately (they test the migration, with FR_OLD_PATHS set themselves). Each changed test ran green on both sides (plain and --fr-ended).

<!-- fr:journal kind=finding scope=debug id=ci-fr-ended created=2026-12-09T20:04:10+00:00 state=fixed -->
### ci-fr-ended · finding [fixed] · CI runs the suite past S1's gate (--fr-ended), as every release from main does

Operator decision (2026-12-09): flip, not add a job (no extra compute). ci.yml's test shards, scoped-tests, artifact-tests and opencode-plugin-test, and .fr/ci.yaml's fast_tier, pass --fr-ended. test_ci_lanes_workflow.py::test_every_ci_test_run_tests_the_side_of_s1s_gate_the_release_ships pins it (red on four jobs before). Trade-off accepted: s1_open_subprocess tests (fr subprocesses on the pre-9.2 side) are skipped in CI; nothing ships on that side from main again.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-09T20:24:57+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · _publish now holds quiet's git push but fr.git_policy.sites.WRITE_SITES still declares only write_branch_file: test_tripwire_product_push fails on both sides

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-09T20:25:02+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · three scenarios still fail under --fr-ended (verification-strategy-resolution writes docs/superpowers/verifications; placement-stealth and placement-move-and-drift assert the old settings copy), so CI with --fr-ended and the release stay red

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-09T20:25:07+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · ensure_memory_branch runs only when the switch is created: a refused fr push after fr-config landed leaves an unrecoverable quiet repo past the gate (init refuses, half_written is None, sync exits 2)

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-09T20:25:13+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · s1-ended.yml and test_s1_ended_workflow.py still say CI runs the open side only; the nightly now duplicates CI and no job runs unmarked tests on the open side

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-09T20:25:20+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · the new empty fr branch carries no README although epics-off-repo R15 wants one at the top of the placement branch

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-09T20:25:27+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · settings_cmd.py:188 `from fr.config import transition` is now unused in init_quiet

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-09T20:25:33+00:00 state=open review_scope=out -->
### d-r7 · finding [open] (reviewer: out of scope) · the scheduled S1 ended workflow was red since at least 2026-12-05 and nobody noticed

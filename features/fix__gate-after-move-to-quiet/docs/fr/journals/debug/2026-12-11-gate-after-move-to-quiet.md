<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-gate-after-move-to-quiet

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T14:54:18+00:00 -->
### repro-1 · repro · t

b

<!-- fr:journal kind=repro scope=debug id=repro-2 created=2026-12-11T14:54:41+00:00 -->
### repro-2 · repro · After move-to-quiet the cut-over gate cannot continue in its ops workspace

(repro-1 is an empty placeholder written by mistake; this is the repro.) fr ops gate --run 2026-12-07-cutover, stage 4: move-to-quiet ran fr placement move --to quiet, which succeeded (origin fr c5453fc08, fr-config 8415ddc42, switch quiet). The apply then ran fr acceptance status in the ops workspace chore/ops-2026-12-07-cutover, which refused: "placement drift: this workspace was set up under placement: repo … run fr placement migrate-branch". Every later fr command there refuses the same way, so no later stage can run.

<!-- fr:journal kind=root-cause scope=debug id=rc-split-plan created=2026-12-11T14:54:52+00:00 -->
### rc-split-plan · root-cause · The move files a run cursor and its plan in different feature roots; the gate reads the plan beside the cursor

placement/move.py _owner gives a run cursor to the run branch (feat/quiet-cutover, features/feat__quiet-cutover) and its plan, plan journal and spec to moved/<spec slug> (features/moved__2026-12-09-quiet-cutover). ops/placement.py plan_dir under quiet reads <run feature root>/<plan_rel>, which does not exist, so the gate finds no ops. plan_dir also refuses while the ops workspace holds plan_rel, and main holds it until land-removal, a later op of this same gate.

<!-- fr:journal kind=root-cause scope=debug id=rc-records-left-behind created=2026-12-11T14:55:02+00:00 -->
### rc-records-left-behind · root-cause · The ops branch records never reach fr

The ops branch holds about 95 journal lines main never had: op records including the rehearse-cutover proof, and op-trust entries. The move copies from the default ref only, so the fr copy of journals/plans/2026-12-07-cutover.md lacks them. Under quiet the gate reads evidence from fr, so rehearse-cutover would read OPEN again.

<!-- fr:journal kind=root-cause scope=debug id=rc-workspace-placement created=2026-12-11T14:55:13+00:00 -->
### rc-workspace-placement · root-cause · A gate ops workspace keeps the placement it was set up under; the gate has no hand-over when its own op moves the repo

The marker records placement: repo; after the switch reads quiet every fr command there refuses (drift guard, R28). Under quiet ops/placement.py reuse_problem also wants the workspace brought up with --acts-for the owner branch. HostGateState (stages [1,3], head on the ops branch) has no notion of the placement changing mid-run.

<!-- fr:journal kind=finding scope=debug id=n-container-worktrees created=2026-12-11T14:55:24+00:00 state=open -->
### n-container-worktrees · finding [open] · A move run in the ops container registers fr and fr-config worktrees at container paths

The move created ~/.cache/fr/worktrees/super-fr/fr and fr-config inside the container (/home/vscode/...), registered in the shared git dir. On the host, fr isolation up then failed: fr-config is already used by worktree at /home/vscode/... Pruned by hand with git worktree prune (both branches were already pushed).

<!-- fr:journal kind=decision scope=debug id=d-approach created=2026-12-11T14:59:07+00:00 decided_by=operator -->
### d-approach · decision · Gate hands over after its own op changes the placement

Operator chose: (a) the gate finds a run's plan by the plan its cursor names, in any feature root; (b) after an op changes the placement the gate carries the ops branch's new journal records into the plan's feature root on fr and re-creates its workspace acting for the run's feature; (c) a one-off repair here.

<!-- fr:journal kind=discovery scope=debug id=disc-more-breaks created=2026-12-11T15:00:24+00:00 -->
### disc-more-breaks · discovery · Three more things stop the gate under quiet for this run

(1) ops/placement.py plan_dir refuses while the ops workspace holds plan_rel; a workspace cut from main holds docs/fr/plans/2026-12-07-cutover until land-removal, an op of this same stage, so the gate deadlocks. (2) .fr/ops.yaml (env_passthrough GH_TOKEN) exists only on the ops branch; under quiet the product .fr/ is ignored and fr-config has no ops.yaml, so gh probes lose the token. (3) Stage 1 ran under repo, so the run has no artifact pin; --artifact-pin <sha> is the existing recovery. A quiet devcontainer mounts the fr worktree (placement.py stealth_devcontainer_refusal docstring), so the absolute --plan path is reachable.

<!-- fr:journal kind=decision scope=debug id=d-scope created=2026-12-11T15:15:31+00:00 decided_by=operator -->
### d-scope · decision · General fixes plus a one-off repair; the next move to quiet must go smooth

Operator chose the general fixes (the move keeps a run's plan and plan journal in the run's feature root; plan_dir refuses only when the product copy differs from fr's) plus a one-off repair for this run, and added: we need to learn from this, the next move to quiet must go smooth. So every break this cut-over hit that a later move would hit too gets a fix or a tracked issue.

<!-- fr:journal kind=finding scope=debug id=f-plan-beside-run created=2026-12-11T15:36:59+00:00 state=fixed -->
### f-plan-beside-run · finding [fixed] · The move keeps a run live plan and plan journal in the run feature root

placement/move.py: _repo_groups maps each live plan to the branches whose run cursors emitted it (_named_plans); _owner gives the plan and its plan journal to that branch when exactly one branch names it. Spec, spec journal and fragment stay in moved/<spec slug>; archived plans and a plan two branches name keep the old rule. Pinned by tests/unit/test_placement_move_run_plan_colocated.py (red before the change: the plan went to moved/2026-01-01-alpha).

<!-- fr:journal kind=finding scope=debug id=f-equal-copy created=2026-12-11T15:37:08+00:00 state=fixed -->
### f-equal-copy · finding [fixed] · Under quiet the gate refuses only a product copy of the plan that differs

ops/placement.py plan_dir: a product workspace holding plan_rel refuses only when _differs finds a file only one side holds or whose bytes differ; a byte-equal copy (the default branch between the move and land-removal) reads the feature root. Pinned by tests/unit/test_ops_gate_plan_dir_quiet.py; tests/unit/test_ops_gate_quiet_writes.py::test_a_plan_the_product_workspace_also_holds_refuses_under_quiet now gives the product a differing ops.yaml.

<!-- fr:journal kind=finding scope=debug id=n-preexisting-own-root-tests created=2026-12-11T15:37:17+00:00 state=open -->
### n-preexisting-own-root-tests · finding [open] · Two tests that read this checkout fail on a clean tree now that the repo is quiet

tests/unit/test_vk_compat_removed.py::test_published_pages_name_no_vk_runner and tests/unit/test_ops_gate_cmd.py::test_plan_rework_help_names_live_or_archived_parents fail without this change too: the second creates a quiet fr worktree that collides with the host one at ~/.cache/fr/worktrees/super-fr/fr. Not caused by this fix.

<!-- fr:journal kind=finding scope=debug id=n-container-worktrees-resolved created=2026-12-11T15:38:50+00:00 state=open resolves=n-container-worktrees tracked_by=derio-net/super-fr#1992 -->
### n-container-worktrees-resolved · finding [deferred → derio-net/super-fr#1992] · resolves n-container-worktrees: A move run in the ops container registers fr and fr-config worktrees at container paths

A different change: where fr creates the quiet worktrees when the move runs in a container. Filed so the next move from a container does not hit it.

<!-- fr:journal kind=finding scope=debug id=n-preexisting-own-root-tests-resolved created=2026-12-11T15:38:50+00:00 state=open resolves=n-preexisting-own-root-tests tracked_by=derio-net/super-fr#1993 -->
### n-preexisting-own-root-tests-resolved · finding [deferred → derio-net/super-fr#1993] · resolves n-preexisting-own-root-tests: Two tests that read this checkout fail on a clean tree now that the repo is quiet

Fails on a clean main too; the tests read the real checkout, which is now quiet. Not caused by this fix.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-11T15:40:29+00:00 state=open review_scope=out -->
### d-r1 · finding [open] (reviewer: out of scope) · A run whose branch is the default branch or fr gets no plan co-location

placement/move.py _repo_groups leaves such a run out of run_branch and named, so its cursor goes to moved/run-<id> and its plan to moved/<spec>; a reader expecting the plan beside the cursor still finds none. Not caused by this change: the rule that excludes those branches predates it.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-11T15:40:29+00:00 state=open review_scope=out -->
### d-r2 · finding [open] (reviewer: out of scope) · The gate reads the spec journal at the pin from the run's feature root, but the move keeps it in moved/<spec>

ops/placement.py _at_pin reads journal_rels(co, 'spec', slug) from the run's own feature root; after a move the spec journal stays in moved/<spec slug> (as fr run adopt leaves it), so the pin's exclusion set misses spec-journal entries. Not caused by this change.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-11T15:40:29+00:00 -->
### review-1 · review · Independent review of the move co-location and the equal-copy rule

A dispatched reviewer read move.py (_owner, _named_plans, _repo_groups), ops/placement.py (plan_dir, _differs), move_paths, adopt.rehome_slug, the gate's callers and the three test files. No in-scope finding: the ownership rule, its fallbacks, merged.yaml and amendment heads per group, the agreement with fr run adopt, _differs's refusals and the security purpose all hold. Two out-of-scope findings: d-r1, d-r2.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-11T15:40:29+00:00 state=open resolves=d-r1 out_of_scope=true -->
### d-r1-resolved · finding [out-of-scope] · resolves d-r1: A run whose branch is the default branch or fr gets no plan co-location

True but predates this change: the move already sends a default-branch or fr-branch run to moved/run-<id>. Filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-11T15:40:29+00:00 state=open resolves=d-r2 out_of_scope=true -->
### d-r2-resolved · finding [out-of-scope] · resolves d-r2: The gate reads the spec journal at the pin from the run's feature root, but the move keeps it in moved/<spec>

True but predates this change: the spec journal's place is the move's existing rule and fr run adopt's. Filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved-2 created=2026-12-11T15:41:14+00:00 state=open resolves=d-r1 tracked_by=https://github.com/derio-net/super-fr/issues/1994 -->
### d-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1994] · resolves d-r1: A run whose branch is the default branch or fr gets no plan co-location

Filed at deliver as https://github.com/derio-net/super-fr/issues/1994.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved-2 created=2026-12-11T15:41:33+00:00 state=open resolves=d-r2 tracked_by=https://github.com/derio-net/super-fr/issues/1995 -->
### d-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1995] · resolves d-r2: The gate reads the spec journal at the pin from the run's feature root, but the move keeps it in moved/<spec>

Filed at deliver as https://github.com/derio-net/super-fr/issues/1995.

<!-- fr:journal kind=finding scope=debug id=setup-config-app-installation-read created=2026-12-12T13:20:04+00:00 state=fixed -->
### setup-config-app-installation-read · finding [fixed] · setup-config-app.sh could never pass for an app on selected repositories

Step 1 read GET user/installations/<id>/repositories with the operator's gh. GitHub answers 403 to gh's OAuth token there whatever its scopes (read:user and user were added live and changed nothing). The test stub answered 200, so the suite was green. Fixed in e2e76b0d3: with --key the script signs a JWT and reads GET repos/<repo>/installation as the app, which also proves the key; without --key it names the page to check. Tests: test_the_app_itself_says_it_reaches_the_repo and the refusal tests beside it, over a stub that answers 403 as GitHub does.

<!-- fr:journal kind=finding scope=debug id=setup-config-app-ruleset-protected created=2026-12-12T13:27:06+00:00 state=fixed -->
### setup-config-app-ruleset-protected · finding [fixed] · setup-config-app.sh took a ruleset for a required review

GET branches/main answers protected: true when only rulesets apply; protection.enabled is the classic protection alone. Live, main has no classic rule and no review rule, yet steps 2-5 were refused. Fixed to read protection.enabled, still refusing when it is absent. Test: test_the_review_check_reads_both_places_and_fails_closed, two new cases.

<!-- fr:journal kind=finding scope=debug id=f-trust-quiet-plan created=2026-12-12T20:24:23+00:00 state=fixed -->
### f-trust-quiet-plan · finding [fixed] · fr ops trust could not trust a quiet plan

The grant was looked up in the gate workspace, which holds no plan under quiet. It is now read and written for the plan in its feature root. Tests beside the fix in d8c094068.

<!-- fr:journal kind=finding scope=debug id=f-required-review created=2026-12-12T20:24:35+00:00 state=fixed -->
### f-required-review · finding [fixed] · A branch that only rulesets protect read as requiring a review

The config app's setup check now needs a complete read of the rules, and counts code-owner and last-push approval (63def0e42, 742e98464, 620beb1de).

<!-- fr:journal kind=finding scope=debug id=f-step-names-row created=2026-12-12T20:24:47+00:00 state=fixed -->
### f-step-names-row · finding [fixed] · A Test Plan step that names a row could not be recorded under quiet

fr closeout outcome now records it in the ledger root of the merged feature (f37fbcf82).

<!-- fr:journal kind=finding scope=debug id=f-walk-label-deadlock created=2026-12-12T20:24:58+00:00 state=fixed -->
### f-walk-label-deadlock · finding [fixed] · A walk recorded after the merge could not pass the gate that holds its row

The walk counted only with the passed label, and the gate needed the walk for that label. The gate's own check now reads the row as it stands once that one label is there; every other view keeps waiting for it. Which gate holds a row is read from its spec as merged. tests/unit/test_ledger_gate_claims.py.

<!-- fr:journal kind=finding scope=debug id=f-moved-spec-and-plan created=2026-12-12T20:25:09+00:00 state=fixed -->
### f-moved-spec-and-plan · finding [fixed] · A moved run's spec, plan, outcomes and owed entries were looked up only in the caller's root

After the move most runs have their spec and plan in another feature root. Finding the spec alone made open ops invisible, so the devops gate could pass. fr.run.held is now the one lookup: the run's own root, then every other, different copies refuse, and a recorded plan that is nowhere refuses. On this repo's fr branch all 176 recorded specs and plans are found.

<!-- fr:journal kind=finding scope=debug id=f-label-owner created=2026-12-12T20:25:21+00:00 state=fixed -->
### f-label-owner · finding [fixed] · Which PR's passed label counts for a row

The row's own PR. A feature that only amended the row counts when its own spec gates the row. A rule that let another cited spec's PR vouch was tried, shown unsound by review (its gate may have passed before the row existed) and removed.

<!-- fr:journal kind=decision scope=debug id=d-no-forgery-defence created=2026-12-12T20:25:32+00:00 -->
### d-no-forgery-defence · decision · The ledger rule stops mistakes, not forgery

The fr branch has no review, so whoever can push it can rewrite it or add the label by hand. Documented as a limit; who may push fr is tracked in derio-net/super-fr#2006.

<!-- fr:journal kind=discovery scope=debug id=disc-hardening-reviews created=2026-12-12T20:25:43+00:00 -->
### disc-hardening-reviews · discovery · Independent and automated reviews of the gate rule

Four rounds by one independent reviewer, plus the automated commit reviews. Every in-scope finding is fixed with a test that failed first. Filed instead: #2005 (a second walk before the label reads contested), #2006 (who can push fr), #2007 (run lookup and re-homed ops).

<!-- fr:journal kind=finding scope=debug id=f-unreadable-second-spec created=2026-12-12T20:29:18+00:00 state=fixed -->
### f-unreadable-second-spec · finding [fixed] · One malformed spec in a later feature could break every acceptance read

Reading an amending feature's spec to see whether it may vouch raised out of the fold. It now vouches for nothing. Fixed together with: the Definition of Done refuses a recorded spec that is nowhere, and differing copies are named by feature, not by local path. Known limit, documented: a row re-opened after its gate passed, by a feature whose own spec does not gate it, is cleared by the earlier label.

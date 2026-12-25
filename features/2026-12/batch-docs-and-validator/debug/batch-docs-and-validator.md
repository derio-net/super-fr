<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-docs-and-validator--batch-docs-and-validator

<!-- fr:journal kind=repro scope=debug id=repro-validator created=2026-12-25T14:07:08+00:00 -->
### repro-validator · repro · validate-plans.sh judges by inputs that are not fr's answer

No fr on PATH, scratch repo. (1) super-fr#2163: a .fr-isolation marker with placement stealth and no origin refs: the product plan is validated, exit 1. (2) super-fr#2164: a valid plan passes (exit 0), then fails as malformed (exit 1) once FR_PLAN_CONFIG_FILE names another repo's config.

<!-- fr:journal kind=ruled-out scope=debug id=one-cause created=2026-12-25T14:07:31+00:00 -->
### one-cause · ruled-out · One shared root cause for all ten issues

Refuted. Three causes: the validator, the docs-check renderer, and prose that fell behind the engine. They share the files this batch owns, not a cause. super-fr#2201 is already corrected on main (AGENTS.md, 'Tests run past S1's transition gate'). super-fr#2152 is corrected there except the unqualified docs/fr/epics path. super-fr#2143 r13 and r14 were corrected by #2145.

<!-- fr:journal kind=root-cause scope=debug id=cause-validator created=2026-12-25T14:08:00+00:00 -->
### cause-validator · root-cause · validate-plans.sh trusts the environment for the format file and never reads the workspace marker

The unset at the top of the fr answer covers the three plans directories but not FR_PLAN_CONFIG_FILE, which a later := then keeps. An unnamed placement is called unknown only from origin/fr-config or origin/fr; stealth leaves neither in the product and records itself only in .fr-isolation.

<!-- fr:journal kind=root-cause scope=debug id=cause-docs-check created=2026-12-25T14:08:25+00:00 -->
### cause-docs-check · root-cause · fr docs check prints paths from the diff without fr.docs.stamps.shown

render.findings_text prints Finding.paths of a stale page raw, and check.py builds the stale and uncovered messages from raw paths. Only the stamp findings escape.

<!-- fr:journal kind=root-cause scope=debug id=cause-prose created=2026-12-25T14:08:51+00:00 -->
### cause-prose · root-cause · Guidance was not updated when the engine changed

super-fr#2143 (r2-r12, r15-r18), #2151, #2152, #2168, #2222 and #2249. Each statement was compared with the current engine. #2249: writeGate reads no pipeline state, so it blocks a base-clone write always.

<!-- fr:journal kind=decision scope=debug id=fix-all-causes created=2026-12-25T14:40:29+00:00 decided_by=operator -->
### fix-all-causes · decision · Fix all three causes in this one PR

Asked because the batch was dispatched as one root cause and there are three. The operator chose to fix all three here, since they share the files this batch owns.

<!-- fr:journal kind=finding scope=debug id=fix-validator created=2026-12-25T14:48:37+00:00 state=fixed -->
### fix-validator · finding [fixed] · validate-plans.sh reads the marker and drops an exported format

When fr names no placement, a .fr-isolation marker that says quiet or stealth makes it unknown: product plans are skipped and one line says so. A plan named there is refused (exit 2) when its format cannot be read, instead of being judged by the product's file. FR_PLAN_CONFIG_FILE is unset with the directories. Both copies are equal. Tests: tests/unit/test_validate_plans_paths_read.py (red before the fix).

<!-- fr:journal kind=finding scope=debug id=fix-docs-check created=2026-12-25T14:49:05+00:00 state=fixed -->
### fix-docs-check · finding [fixed] · Every name fr docs prints is escaped

The stale and uncovered findings go through fr.docs.stamps.shown, and so do the page, glob and error texts of the other findings, the placement finding and fr docs status, which had the same leak. Tests: tests/unit/test_docs_check.py (red before the fix).

<!-- fr:journal kind=finding scope=debug id=fix-prose created=2026-12-25T14:49:24+00:00 state=fixed -->
### fix-prose · finding [fixed] · Guidance matches the engine

super-fr#2143 r2-r12 and r15-r18 in the triage and wave-driver pages, the triage skill with its mirrors, and the command help; #2151 README; #2152 AGENTS.md; #2168 the fr-goal page; #2222 docs-currency; #2249 docs/omp.md. #2201 needed no change: main already says it right.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-25T15:02:53+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A named plan is still judged by the product's format file when only origin/fr was fetched

scripts/validate-plans.sh:178. An unknown placement with origin/fr but no origin/fr-config leaves PROFILE at the product's .fr/plan-config.yaml. Same on main, but contrary to this fix's claim that such a plan is refused.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-25T15:03:17+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · The --after help still says a batch must be merged first

commands/triage_batch_cmd.py:493: the statement super-fr#2143 r9 corrects.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-25T15:03:45+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · The settled entry overstates stage merged for a parent issue

docs/explainers/fr-triage.md:241. derive_stage drops merged while a child is open or the child list is incomplete.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-25T15:04:10+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · The triage skill still describes check as a delta

fr-triage SKILL.md:56 and its mirrors: super-fr#2143 r2 was fixed on the page only.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-25T15:04:35+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · A module docstring still says adopt renames the branch

commands/triage_batch_cmd.py:13: the statement super-fr#2143 r10 corrects.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-25T15:05:11+00:00 state=open review_scope=out -->
### d-r6 · finding [open] (reviewer: out of scope) · The help of fr triage claim list and origins check says Always exits 0

commands/triage_claim_cmd.py:115 and commands/triage_origins_cmd.py:141. Both exit 2 when their facts are missing. Older than this change, and not among the IDs of super-fr#2143.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-25T15:06:29+00:00 state=open resolves=d-r6 out_of_scope=true -->
### d-r6-resolved · finding [out-of-scope] · resolves d-r6: The help of fr triage claim list and origins check says Always exits 0

Older than this change. The operator is asked whether to fix it here or file it.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-25T15:22:17+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A named plan is still judged by the product's format file when only origin/fr was fetched

An unknown placement always reads the format from origin/fr-config, and names the fetch (exit 2) when it was not fetched. Pinned for a marker and for origin/fr alone.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-25T15:22:44+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: The --after help still says a batch must be merged first

The --after help and the model's comment name both ways a dependency is met.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-25T15:23:12+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: The settled entry overstates stage merged for a parent issue

The entry says a parent with an open or unread child is not settled.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-25T15:23:38+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: The triage skill still describes check as a delta

The skill and both mirrors say check keeps no record, so findings recur.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-25T15:24:05+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: A module docstring still says adopt renames the branch

The docstring says adopt renames no branch under quiet and stealth.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved-2 created=2026-12-25T15:24:33+00:00 state=fixed resolves=d-r6 answered_by=operator -->
### d-r6-resolved-2 · finding [fixed] · resolves d-r6: The help of fr triage claim list and origins check says Always exits 0

The operator chose to fix it here. Both helps name exit 2 for missing or unreadable facts.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-25T15:34:40+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · The adopt text promises to supersede an open PR, which no served placement can reach

triage_batch_cmd.py:15 and the fr-triage skill with its mirrors. old_open is filled only for a rename, which is refused under quiet and stealth. The batch adopt help also leaves out the default-branch case.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-25T15:35:15+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · The fr-origins skill still says origins check always exits 0

fr-origins SKILL.md:30 and its mirrors: the claim d-r6 corrected in the help.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-25T15:35:48+00:00 state=open review_scope=out -->
### d-r9 · finding [open] (reviewer: out of scope) · The cli.md sync tests fail when they run without the rest of the suite

tests/conftest.py:434 imports fr.commands.triage_kanban_cmd before fr.commands.triage, so `fr triage batches` is registered before `admit` and the generated tree differs from docs/reference/cli.md. test_tripwire_readme_sync.py and test_readme_sync_gate.py run alone: 3 failed. The reviewer saw the same on origin/main. A larger selection of tests passes, and so does CI on main.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-25T15:36:19+00:00 state=open resolves=d-r9 out_of_scope=true -->
### d-r9-resolved · finding [out-of-scope] · resolves d-r9: The cli.md sync tests fail when they run without the rest of the suite

Older than this change. The operator is asked whether to fix it here or file it.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-25T16:14:36+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: The adopt text promises to supersede an open PR, which no served placement can reach

The docstring, the skill and its mirrors no longer promise it, and the help names the default-branch case.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-25T16:14:52+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: The fr-origins skill still says origins check always exits 0

The skill and its mirrors name exit 2.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved-2 created=2026-12-25T16:23:44+00:00 state=fixed resolves=d-r9 answered_by=operator -->
### d-r9-resolved-2 · finding [fixed] · resolves d-r9: The cli.md sync tests fail when they run without the rest of the suite

The operator chose to fix it here. The fixture imports the whole triage tree first; both test files pass on their own (21 passed).

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-25T16:24:05+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · The page says adopt asks before it pushes or opens a PR, which no served placement can reach

docs/explainers/fr-triage.md:366. Past the rename gate adopt has nothing to push and no PR to open.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-25T16:24:25+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: The page says adopt asks before it pushes or opens a PR, which no served placement can reach

The page says that adopt pushes no branch and opens no pull request.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-25T16:24:47+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · The page says ci none in .fr/profiles.yaml lifts the checks refusal, but the driver never reads fr-config for it

docs/explainers/fr-wave-driver.md:619. ci_none_at snapshots only the product's default branch.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-25T16:25:10+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: The page says ci none in .fr/profiles.yaml lifts the checks refusal, but the driver never reads fr-config for it

The page says that the driver decides it from the default branch alone and does not read fr-config for it.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-25T16:25:32+00:00 state=open review_scope=out -->
### d-r12 · finding [open] (reviewer: out of scope) · The driver ignores a ci none declared in the configuration space

packages/fr/src/fr/triage/ci_none.py:26-31 reads only the product's default branch. Under quiet a repo that records its ci service as none on fr-config, with a workflow file on the default branch, still waits for checks, and queue_refusal refuses queue.ci none there. Resolve the declaration through the configuration space; keep the CI file detection on the default branch.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-25T16:25:49+00:00 state=open resolves=d-r12 out_of_scope=true -->
### d-r12-resolved · finding [out-of-scope] · resolves d-r12: The driver ignores a ci none declared in the configuration space

Older than this change, and super-fr#2143 excludes queue behaviour. Filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved-2 created=2026-12-25T16:26:24+00:00 state=open resolves=d-r12 tracked_by=https://github.com/derio-net/super-fr/issues/2250 -->
### d-r12-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2250] · resolves d-r12: The driver ignores a ci none declared in the configuration space

Filed at deliver as https://github.com/derio-net/super-fr/issues/2250.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-25T16:30:26+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · A named plan is judged by the product's format file when the fetched origin/fr-config holds none

scripts/validate-plans.sh:192. Under an unknown placement PROFILE stayed at the product's .fr/plan-config.yaml when the branch had no such file.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-25T16:30:41+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: A named plan is judged by the product's format file when the fetched origin/fr-config holds none

No format on that branch now means the default one. The new test failed before the fix, with and without a marker, in both copies.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-25T16:36:28+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · A plan is judged by the product's format file when fr names a path with an apostrophe

scripts/validate-plans.sh:_fr_answer dropped a path that shlex writes with an escaped apostrophe, so the product's format file filled in and the plans directories were not read. Older than this change, but it breaks the rule this fix sets.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-25T16:36:42+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: A plan is judged by the product's format file when fr names a path with an apostrophe

_fr_answer decodes the one escape shlex writes. The new test failed before the fix in both copies; also run with bash 3.2.

<!-- fr:journal kind=review scope=debug id=d-review created=2026-12-25T16:40:02+00:00 -->
### d-review · review · Independent review of the final head, no findings

LastHead read the whole diff and the no-follow-up declaration at head b25d70dff1 and raised nothing.
Earlier reviews of earlier heads raised d-r1 to d-r14. Thirteen are fixed here, each with the operator's
answer where it was out of scope (d-r6, d-r9); d-r12 is filed as super-fr#2250.

<!-- fr:journal kind=finding scope=debug id=ci-first-run created=2026-12-25T17:02:04+00:00 state=fixed -->
### ci-first-run · finding [fixed] · The first CI run was red for the change fragment and two long sentences

Under quiet a product branch adds no .changes file, so the fragment now lies on the fr branch (fr change add). Two sentences of docs/reference/dispatch-lifecycle.md were over the 25-word limit and are split. Product commit 99acacadc8.

<!-- fr:journal kind=review scope=debug id=d-review-2 created=2026-12-25T17:04:03+00:00 -->
### d-review-2 · review · Independent review of the delivery head, no findings

DeliveryReview read commit 99acacadc8, the whole diff, the change fragment and the no-follow-up
declaration, and raised nothing.

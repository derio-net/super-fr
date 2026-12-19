<!-- fr:journal-schema=6 -->
# Journal: 2026-12-07-cleanup-and-default

<!-- fr:journal kind=review scope=plan id=s5-plan-rereview created=2026-12-19T05:42:09+00:00 -->
### s5-plan-rereview · review · Supplemental independent plan review: SfivePlan (reviewer), seven in scope

After inferred adoption, before advance. Reviewed 441c4a4 against v10.1.1. Fixed in 76f220c: plancheck-1 retry proof-op on incomplete apply; 2 durable tracking publication; 3 D27 preflights; 4 non-executable scenario; 5 bounded proof summary; 6 environment prompt regressions; 7 preserve config-only inputs. Plancheck-8 identifies existing native reverse movement unrelated to the requested rollout. Do not remove unrelated native code; D24 prohibits any reverse operation or undo in the S5 rollout.

<!-- fr:journal kind=decision scope=plan id=p1-retire-workflow-per-repo created=2026-12-19T06:14:06+00:00 phase=1 -->
### p1-retire-workflow-per-repo · decision · Refuse the retired release mode without stopping other repositories (phase 1)

Keep `workflow` readable so the driver and individual work entry points can refuse it explicitly. An unstated mode is reported and behaves as `none`. `train` is the only mode in which the guarded workflow checks and tags a landed release.

<!-- fr:journal kind=discovery scope=plan id=p1-train-release-proof created=2026-12-19T06:14:06+00:00 phase=1 -->
### p1-train-release-proof · discovery · The actual train program preserves both fragment identities in the cutover rehearsal (phase 1)

The fixture gives the train program a pinned fr commit, the same-repo PR and the fork PR that uses the same branch name. Both summaries appear in the release commit without changing any artifact or deleting either fragment. The queue-trains fixture separately exercises tag and refusal against a local forge fixture.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-19T06:14:06+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

The green change deletes the retired hold data and decision branches; the shared gate and environment decision remains unchanged and needed no separate refactor.

<!-- fr:journal kind=review scope=plan id=s5-phase-1-review created=2026-12-19T06:32:10+00:00 phase=1 -->
### s5-phase-1-review · review · Phase 1 independent review by SfiveTrainReview (phase 1)

SfiveReviewOne supplemental: protection scope, refused rehomes, pending/in-flight liveness, foreground merge and missing-CI board. Its specialist return did not parse as a fenced block; requested a fresh formal review. SfiveTrainReview independently identified p1-r1 through p1-r11. Ten in scope fixed, one pre-existing (p1-r10). External replay confirmed protection scope, drift, board and the two-batch stop. The security, tests and errors lenses were already recorded. Release evidence: 13 mixed rows keep surviving promises, 5 superseded rows retired, acceptance check 1037 OK. Bounded tier had worker crashes/import mismatches; affected files rerun serially (193 passed). CI is authoritative.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Setup narrowed protected ruleset scopes (phase 1)

Existing protected branch and tag patterns were lost on repair.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · Foreground merge could poll a refused repo (phase 1)

The merge verb missed the refusal at startup and after recollection.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Refused batches and operator requests kept the driver polling (phase 1)

drive_pass counted blocked work as live.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Restart and drift could act on refused sessions (phase 1)

Runner-wide restarts and major-version rehoming could reach held workers.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The board omitted refusals without queue.ci (phase 1)

Next up could name refused batches.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Queue release requests and retries recorded new work on workflow repos (phase 1)

triage_queue_cmd discarded facts before recording requests.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · Unmet dependencies on workflow batches prevented a stalled exit (phase 1)

batch_drive counted a dependent chain as pending.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · A permitted gate could label issues of a refused repo (phase 1)

awaiting_unlabelled included targets regardless of their own repo.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · Retained publication helpers lost race and retry coverage (phase 1)

The removed release fixture covered interrupted publication and concurrent tags.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=out -->
### p1-r10 · finding [open] (reviewer: out of scope) · Existing checker and fragment Git reads inherit the workflow environment (phase 1)

At base 9120a5d08c22 scripts/release_check.py:70 and scripts/changes.py:244,420 already passed the environment through to ordinary Git reads. The fr decision remains credential-free.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-19T06:32:10+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · A repository refusal could name an already landed batch (phase 1)

The first batch represented the repo after landing while the second kept polling.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Setup narrowed protected ruleset scopes (phase 1)

428473275e preserves all protected includes or refuses conflicting exclusions or targets. Offline protection regressions passed.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: Foreground merge could poll a refused repo (phase 1)

7038174e33 refuses up front and checks the refusal on later passes. Named and unnamed merge tests passed.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Refused batches and operator requests kept the driver polling (phase 1)

7038174e33 keeps the Need but excludes refused work from liveness. Mixed and stalled cases passed.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Restart and drift could act on refused sessions (phase 1)

7038174e33 skips denied repos before runner lookup and spares their handles. Cloud and mixed restart fixtures passed.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The board omitted refusals without queue.ci (phase 1)

7038174e33 keeps the refusal with or without CI and suppresses every refused batch. Both board cases passed.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Queue release requests and retries recorded new work on workflow repos (phase 1)

f78dd64479 refuses new work in preview and execution while preserving cancellation. No-write tests passed.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: Unmet dependencies on workflow batches prevented a stalled exit (phase 1)

f78dd64479 blocks transitively through unmet dependencies only. Reverse order and satisfied landing cases passed.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: A permitted gate could label issues of a refused repo (phase 1)

f78dd64479 excludes refused targets when collecting candidates. Mixed target test passed.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: Retained publication helpers lost race and retry coverage (phase 1)

f78dd64479 restores tests against the actual train checker and local bare remote. Retry uses original tag; unreadable releases refuse; only same-commit races pass.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=open resolves=p1-r10 out_of_scope=true -->
### p1-r10-resolved · finding [out-of-scope] · resolves p1-r10: Existing checker and fragment Git reads inherit the workflow environment (phase 1)

Verified on base and not introduced by the cleanup. Retain the current decision boundary; separate checker hardening is outside S5.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-19T06:32:10+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: A repository refusal could name an already landed batch (phase 1)

0bf4637e63 stops on owner_repo rather than the representative batch. Both landing orders and independent replay passed.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved-2 created=2026-12-19T06:34:46+00:00 phase=1 state=open resolves=p1-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2109 -->
### p1-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2109] · resolves p1-r10: Existing checker and fragment Git reads inherit the workflow environment (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2109.

<!-- fr:journal kind=discovery scope=plan id=4fe65abeee3a created=2026-12-19T06:55:38+00:00 phase=2 -->
### 4fe65abeee3a · discovery · The new quiet-default scenario runs directly like the existing scenarios (phase 2)

The file tool created tests/scenarios/quiet-default.sh executable (100755). t4r confirmed this matches all 129 existing scenario scripts and directed that the mode and direct-execution harness stay unchanged. No permission command was issued. The installed candidate passed through the original harness.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-19T06:55:38+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

The disk and pushed readers already share parse_folder and the existing item gate; a separate parser or shape-specific check would duplicate them.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-19T06:55:38+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

The parent approved expanding the file list to packages/fr/src/fr/commands/common.py so build_plan_report can take a validated Plan as well as a Path. This keeps one observe/render/diff path and never reparses a virtual directory.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-19T06:55:38+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

Both run adapters already forward the entire brief. Fetch guidance belongs once in render_brief; only the cncd payload builder needs a separate file source.

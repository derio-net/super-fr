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

<!-- fr:journal kind=review scope=plan id=s5-phase-2-review created=2026-12-19T07:14:40+00:00 phase=2 -->
### s5-phase-2-review · review · Independent review of pushed inputs, liveness and publication by SfiveBridgeReview (phase 2)

SfiveBridgeReview returned p2-r1 through p2-r9, all in scope. Supplemental offline replays also covered stale default refs, confirmed closed-out squash merges, blank and null REST replies, quoted markers, recovered dependencies and mixed trackers. The correction at 747a77a71a86 uses a read-only comparison with origin before effects; fetch the default branch together with fr and fr-config. The installed scenario uses its own temporary home and proves both failure and success cleanup. Red-first regressions followed by 683 passing serial tests, including the installed scenario, plus Ruff and mypy. Bounded tier earlier hit worker/import-collection errors; all affected files replayed serially (175 passed). CI remains the suite witness. Supplemental recheck at 40cc2bd6bc64 also covers a second interruption during recovery, missing raw merge and ownership fields versus an explicitly deleted fork, and placement writeback without inferring an unrelated local checkout. Seven new regressions first failed, then 355 serial tests including the installed scenario passed with lint and types.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · A worktree-free bridge lost protected tracking policy (phase 2)

A local profiles file was required even when the fetched configuration supplied one.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · A product plan bypassed the quiet tick checks (phase 2)

The fast return preceded placement lookup and could also bypass stealth refusal.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · A rewritten claim could revive landed work (phase 2)

The tip alone omitted old heads and squash evidence on earlier branches.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · An unclaimed plan blocked all live roots (phase 2)

A supported waiting state was treated as unknown merge evidence.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Recovered tracking did not reconcile the queue (phase 2)

A removed or changed runner label survived publication retry.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · Undispatch permanently blocked a new issue (phase 2)

A closed issue once published and then cleared was treated as an interrupted creation.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Uncertain creates omitted recovery guidance (phase 2)

A failed create could have landed without returning a URL.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Discovery silently omitted a linked plan folder (phase 2)

Folder-shaped files were discarded before mode checks.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-19T07:14:40+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · Tracker identity displaced product identity (phase 2)

Another tracker could misdirect the merge check and physical references.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: A worktree-free bridge lost protected tracking policy (phase 2)

Read fetched profiles through the normal protection policy even without a config worktree. A protected tracking-none bridge fixture refuses before forge reads.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: A product plan bypassed the quiet tick checks (phase 2)

Check placement first. Direct tick of a local-only product plan refuses before tracker writes.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: A rewritten claim could revive landed work (phase 2)

Read historical claims in bulk and check their individual bases and heads and the strict forge evidence for every claimed branch. Dropped heads and renamed landed branches stay excluded.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: An unclaimed plan blocked all live roots (phase 2)

Skip genuinely unclaimed roots in bulk and name adoption on a specific request. Confirmed squash closeouts also leave unrelated roots available.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Recovered tracking did not reconcile the queue (phase 2)

Validate canonical ownership and re-observe and project the recovered tracking URLs before applying. The retry fixture restores the runner and renders the real predecessor issue number.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: Undispatch permanently blocked a new issue (phase 2)

Exclude previously published and cleared closed URLs using pushed phase history. The new issue leaves its predecessor closed.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Uncertain creates omitted recovery guidance (phase 2)

Report uncertainty and retry in text and JSON and stop creating dependants after a failed quiet create. The response-loss fixture recovers without duplicates.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Discovery silently omitted a linked plan folder (phase 2)

Inspect the raw listed names for files at plan directory boundaries before filtering. The mixed link fixture refuses the whole listing.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-19T07:14:40+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: Tracker identity displaced product identity (phase 2)

Carry the product on the snapshot through tick and into refs and links and the ingest payload. Issue routing stays on the tracker. A mixed fixture checks both dispatch and subsequent squash refusal.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-19T07:39:30+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

The fresh-origin checks are separate from the shared quiet writer; explicit repair and environment validation still use the existing paths, so no additional refactor was needed.

<!-- fr:journal kind=review scope=plan id=s5-phase-3-review created=2026-12-19T08:18:14+00:00 phase=3 -->
### s5-phase-3-review · review · Independent review of fresh-origin initialization by SfiveDefaultReview3 (phase 3)

The first formal dispatch (SfiveDefaultReview) failed on the provider's usage limit and returned nothing; a second (SfiveDefaultReview2) reviewed an incomplete commit, 6f949e09, whose selective commit had dropped reformatted hunks, and was cancelled with its verdict discarded. SfiveDefaultReview3 reviewed 40cc2bd6bc64..d70298280d2d and found no blocking defect and four in-scope findings, p3-r1 to p3-r4. Supplemental offline replays before it covered a split or changed push target, a local branch made during the prompt, a remote ref namespace conflict, a malformed app answer, local origins and a rules-only path; after it, a lost reply from a push that landed. All were fixed red-first by 74e70c83. Evidence: a clean archive of 74e70c83 passed 297 focused tests, and the installed scenarios passed. R41 stays off.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-19T08:18:14+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · Hints still name plain fr settings init for environments (phase 3)

release_status.py, verification/spec_section.py and docs/tester-gate.md predate the quiet default.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-19T08:18:14+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · Setup discovery after the push could raise (phase 3)

An OSError in the forge reads lost the success line and left a retry refused.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-19T08:18:14+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · A forge that will not enforce the rule lost its reason (phase 3)

NotEnforced.reason was dropped from the guidance.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-19T08:18:14+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · Fresh-origin refusals named no way forward (phase 3)

An empty origin and a pushInsteadOf rewrite read as unreadable or as a split URL.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-19T08:18:14+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: Hints still name plain fr settings init for environments (phase 3)

The hints now name fr-config under quiet and fr settings init --repo under repo.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-19T08:18:14+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: Setup discovery after the push could raise (phase 3)

setup_steps reports unknown and a check command instead of raising, app_status treats OSError and RuntimeError as unknown, and the success line names both published commits. Tested for the client and the variable read.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-19T08:18:14+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: A forge that will not enforce the rule lost its reason (phase 3)

The rule-missing line carries the forge's reason. Tested.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-19T08:18:14+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: Fresh-origin refusals named no way forward (phase 3)

An empty or unborn origin says to push first or use --repo; any push URL other than the fetch URL names pushurl, pushInsteadOf, --quiet and --repo. Tested.

<!-- fr:journal kind=discovery scope=plan id=p4-forward-recovery created=2026-12-19T09:05:51+00:00 phase=4 -->
### p4-forward-recovery · discovery · A quiet switch alone does not establish a completed move (phase 4)

The recovery review found a configuration-only move refused for lack of artifacts, a stale copy checkpoint that could publish the product, a stale switch that allowed removal after a carried file disappeared, a removal merge disconnected from the current default, and lost settings after removal. Native moves now carry configuration alone and check the retained copy and remote files; adoption verifies merge ancestry and the saved switch text. A visible app with a failed check stays pending without another setup write.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-19T09:05:51+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

The script shares the installed settings, queue and move readers through a read-only pipe, so no duplicate policy parser needed extraction.

<!-- fr:journal kind=review scope=plan id=s5-phase-4-review created=2026-12-19T09:43:17+00:00 phase=4 -->
### s5-phase-4-review · review · Independent review of mixed-estate adoption by SfiveAdoptReview (phase 4)

SfiveAdoptReview (anthropic/claude-opus-5-5:xhigh) reviewed 74e70c83..361f013c and raised p4-r1 to p4-r14 in scope and p4-r15 out of scope. Before it, independent offline reviews had driven red-first fixes for owed app and rule checks, cached-scope state repos, idle queue slots, a visible app on a failed check, and five recovery cases at the native move seam (config-only carry, stale copy, carried-file recheck, removal on the current default, carried settings). All in-scope findings are fixed red-first in d14947de: 21 of 22 new tests fail at 361f013c and pass at d14947de; 1485 scoped tests and the installed quiet_default scenario pass; docs current.

<!-- fr:journal kind=discovery scope=plan id=p4-review-fixes created=2026-12-19T09:43:17+00:00 phase=4 -->
### p4-review-fixes · discovery · The adoption script needs native help to finish a move under git.pr: ask (phase 4)

The removal PR could not open under git.pr: ask because fr pr create needs a run or debug journal. The native move now opens it on explicit opt-in (--open-removal-pr), draft only, through its own terminal gate.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · plan["source"] is pinned forever: a default-branch move during a config-PR pause or after a refused step strands the move (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · Checkpoint requires the fr tip to equal the copy and local fr to equal remote, never fast-forwarded (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · Completion requires the merged removal PR's head to equal the saved SHA; an updated removal draft never corroborates (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · The plan is never retired; later reviewed fr-config changes make a finished repo permanently config-mismatch (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · The fixture gives every fr-config the full ruleset, so the rule step a real fresh init needs is never covered (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · Under git.pr: ask the removal PR cannot open (no run or debug journal) and the docs give no way forward (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · Setup refusals all print summary unreadable=1, dropping the safe reason code (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · docs/fr-writer-trust.md covers move_write.py, changed in this phase, but was neither edited nor re-stamped (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · An app choice is saved before the review-required check and cannot be withdrawn (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r10 · finding [open] (reviewer: in scope) · app-yes/app-no count only this run's fresh authorizations (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r11 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r11 · finding [open] (reviewer: in scope) · read_inventory's narrow catch lets one escape make every later repo unreadable; EOF at the app key prompt aborts the loop (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r12 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r12 · finding [open] (reviewer: in scope) · Redacted ids are an unsalted hash of the guessable repo name (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r13 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r13 · finding [open] (reviewer: in scope) · Archived repos are listed regardless of fr-enablement (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r14 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=in -->
### p4-r14 · finding [open] (reviewer: in scope) · Marketplace delivery of scripts/fr-adopt-quiet.py is not pinned (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r15 created=2026-12-19T09:43:17+00:00 phase=4 state=open review_scope=out -->
### p4-r15 · finding [open] (reviewer: out of scope) · The native move prints an fr pr create command that refuses under git.pr: ask on a branch with no run (phase 4)

SfiveAdoptReview at 361f013c.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: plan["source"] is pinned forever: a default-branch move during a config-PR pause or after a refused step strands the move (phase 4)

Follows an advancing default branch the way the native move does and leaves newer product content untouched; test_default_advance_preserves_new_product_content.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: Checkpoint requires the fr tip to equal the copy and local fr to equal remote, never fast-forwarded (phase 4)

Requires the copy to be an ancestor of fr and fast-forwards local fr under the lock only; test_fr_append_fast_forwards_only_a_related_copy, test_resume_between_copy_push_and_native_checkout.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: Completion requires the merged removal PR's head to equal the saved SHA; an updated removal draft never corroborates (phase 4)

Accepts an updated removal PR only when its merged first-parent delta removes exactly the expected inputs; test_updated_removal_needs_exact_merged_delta.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: The plan is never retired; later reviewed fr-config changes make a finished repo permanently config-mismatch (phase 4)

Retires a proven move, so later reviewed fr-config changes do not re-open it; test_completed_move_accepts_later_reviewed_configuration.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: The fixture gives every fr-config the full ruleset, so the rule step a real fresh init needs is never covered (phase 4)

The fixture init leaves fr-config unprotected as the real init does, and the rule step stays owed; test_fresh_init_owes_rules_until_the_tip_is_reviewed, test_quiet_default.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: Under git.pr: ask the removal PR cannot open (no run or debug journal) and the docs give no way forward (phase 4)

Native opt-in `fr placement move --to quiet --open-removal-pr OWNER/REPO@SHA` opens a draft through the move's own terminal gate, re-reads the remote after approval and never duplicates; the standalone move still only prints the command; test_adoption_draft_checks_the_remote_after_approval, test_adoption_uses_the_native_bound_draft_gate, test_redacted_apply_cannot_approve_through_the_controlling_terminal.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: Setup refusals all print summary unreadable=1, dropping the safe reason code (phase 4)

Setup refusals print their fixed reason code; test_setup_refusals_report_only_the_safe_reason, test_missing_installation_and_missing_reader_are_named.

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: docs/fr-writer-trust.md covers move_write.py, changed in this phase, but was neither edited nor re-stamped (phase 4)

docs/fr-writer-trust.md and docs/verification-strategies.md updated; fr docs check is current.

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: An app choice is saved before the review-required check and cannot be withdrawn (phase 4)

`--no-app` withdraws an owed app choice without a forge write; test_declining_an_owed_app_clears_the_choice_without_a_write.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r10 -->
### p4-r10-resolved · finding [fixed] · resolves p4-r10: app-yes/app-no count only this run's fresh authorizations (phase 4)

App counts come from saved choices; test_summary_counts_saved_app_choices_on_an_interactive_retry, test_pending_pr_still_counts_the_earlier_app_choice.

<!-- fr:journal kind=finding scope=plan id=p4-r11-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r11 -->
### p4-r11-resolved · finding [fixed] · resolves p4-r11: read_inventory's narrow catch lets one escape make every later repo unreadable; EOF at the app key prompt aborts the loop (phase 4)

The reader answers unreadable for one request and stays alive; EOF at the key prompt refuses that repo only; test_reader_survives_an_exception_in_one_request, test_end_of_input_at_app_key_does_not_skip_other_selections.

<!-- fr:journal kind=finding scope=plan id=p4-r12-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r12 -->
### p4-r12-resolved · finding [fixed] · resolves p4-r12: Redacted ids are an unsalted hash of the guessable repo name (phase 4)

Redacted ids use a private random salt; test_redacted_ids_are_private_and_stable_only_with_saved_state.

<!-- fr:journal kind=finding scope=plan id=p4-r13-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r13 -->
### p4-r13-resolved · finding [fixed] · resolves p4-r13: Archived repos are listed regardless of fr-enablement (phase 4)

An archived repo is listed only if fr-enabled; test_an_archived_repo_must_still_be_enabled.

<!-- fr:journal kind=finding scope=plan id=p4-r14-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=fixed resolves=p4-r14 -->
### p4-r14-resolved · finding [fixed] · resolves p4-r14: Marketplace delivery of scripts/fr-adopt-quiet.py is not pinned (phase 4)

The marketplace install guard covers scripts/fr-adopt-quiet.py.

<!-- fr:journal kind=finding scope=plan id=p4-r15-resolved created=2026-12-19T09:43:17+00:00 phase=4 state=open resolves=p4-r15 out_of_scope=true -->
### p4-r15-resolved · finding [out-of-scope] · resolves p4-r15: The native move prints an fr pr create command that refuses under git.pr: ask on a branch with no run (phase 4)

The standalone move prints an fr pr create command that needs a run journal under git.pr: ask; this predates S5 and the standalone default stays unchanged on purpose. The adoption path uses the new opt-in draft gate instead.

<!-- fr:journal kind=review scope=plan id=s5-lens-review created=2026-12-19T11:44:52+00:00 -->
### s5-lens-review · review · Lens review of the whole S5 diff by five reviewers

One reviewer per lens (docs-accuracy, errors, security, simplicity, tests) over 9120a5d0..d14947de with the shape file, each dispatched individually; models anthropic/claude-opus-5-5 (medium/high). 30 findings, all in scope, all fixed red-first: round 1 a3915b2, round 2 84cf30b, D28 pin 7c8dae3..fd878f2 (operator decision for l-security-r1, independently reviewed), placement-refusal coverage ddf277f. An earlier batched dispatch was cancelled before any output because fr cannot attribute a multi-agent receipt.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-exit-gates.md said an asked final waits on the ledger; release_program refuses and the queue drops it

SfiveLensDocs2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · gate-backfill.md and fr-exit-gates.md compared a candidate with the newest RC; the rule uses the newest contained tag of any kind

SfiveLensDocs2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · QuietPlans.live silently skipped pushed features awaiting fr run adopt under --all and discovery

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A failed snapshot IssueCreate dropped later mutations without listing them

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · Every quiet dispatch failure was labelled stale_artifact with an origin/fr prefix

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · fr-adopt-quiet dropped causes in non-terminal runs

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · git() reported every failure as clone-refused

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · A timed-out write step read as unreadable

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · The preview exited 0 with unreadable or blocked repos

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · publish_fresh ignored update-ref exits

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · setup_steps dropped causes

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · open_removal_pr collapsed forge errors and seven preconditions

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-errors-r11 · finding [open] (reviewer: in scope) · setup-config-app.sh --rules-only without fr-config said done

SfiveLensErrors2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · Quiet dispatch ran plan and spec text from unreviewed origin/fr, unbound to what apply published

SfiveLensSecurity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · An already-quiet repo counted completed on effective rules alone

SfiveLensSecurity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · The quiet-eligibility input test was written three times

SfiveLensSimplicity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · The workflow-release refusal ran through a second channel beside refused_repos

SfiveLensSimplicity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · The inputs-unchanged comparison was written four ways and QuietPlans.live was too long

SfiveLensSimplicity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · A fourth local-URL rule

SfiveLensSimplicity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · The notice was guarded twice

SfiveLensSimplicity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · scripts/release.py no longer said what it is

SfiveLensSimplicity2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The adoption script was tested only against fake fr output

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No route test for ref= in the real clients

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The fake did not record ref-scoped probes

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · publish_fresh against a concurrent creator untested

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · Unverified NotEnforced output untested

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · Fail-closed evidence reads untested

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · _restart_sessions wiring untested

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · The notice test read source comments

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-19T11:44:52+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · open_removal_pr refusals untested

SfiveLensTests2 at d14947de.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-exit-gates.md said an asked final waits on the ledger; release_program refuses and the queue drops it

Corrected the page (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: gate-backfill.md and fr-exit-gates.md compared a candidate with the newest RC; the rule uses the newest contained tag of any kind

Corrected both pages (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: QuietPlans.live silently skipped pushed features awaiting fr run adopt under --all and discovery

Named in apply and discovery notices, never dispatched; test_apply_all_names_a_plan_awaiting_adoption, test_waiting_plan_does_not_hide_claimed_plans (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A failed snapshot IssueCreate dropped later mutations without listing them

ApplyResult.not_attempted listed in text and JSON; test_a_failed_create_names_the_mutations_it_never_tried (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: Every quiet dispatch failure was labelled stale_artifact with an origin/fr prefix

Labelled by cause (forge_off, gh_error, settings, stale_artifact, later unpinned/unprotected); test_quiet_discovery_reports_unreadable_inputs, test_quiet_tick_labels_a_forge_failure_as_one (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: fr-adopt-quiet dropped causes in non-terminal runs

Fixed reason in output, cause in the private log; test_native_and_reader_failures_stay_in_the_private_log (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: git() reported every failure as clone-refused

Distinct ancestry and checkpoint refusals; test_foreign_checkpoint_is_distinct_from_a_clone_failure (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: A timed-out write step read as unreadable

Names the step and a possibly landed write; test_interrupted_write_may_have_landed_and_retry_reads_the_remote (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: The preview exited 0 with unreadable or blocked repos

Nonzero; test_preview_is_incomplete_for_each_problem_alone (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: publish_fresh ignored update-ref exits

Checked, with fetch guidance; test_failed_tracking_update_says_the_switch_is_live_and_how_to_fetch_it (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: setup_steps dropped causes

Sanitised cause kept; test_unknown_rule_reports_a_safe_cause_not_missing (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: open_removal_pr collapsed forge errors and seven preconditions

Distinct fixed reasons and a sanitised forge cause; test_removal_draft_rejects_another_open_target_or_sanitises_a_forge_failure (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-errors-r11 -->
### l-errors-r11-resolved · finding [fixed] · resolves l-errors-r11: setup-config-app.sh --rules-only without fr-config said done

Exits nonzero naming the branch; test_rules_only_refuses_to_report_done_without_a_branch (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: Quiet dispatch ran plan and spec text from unreviewed origin/fr, unbound to what apply published

Operator decision D28 (spec journal s5-dispatch-pin, R42): dispatch pinned to a reviewed pin on protected fr-config, re-verified every tick, workers get the pinned bytes; strict pin parse, pinned runner bytes and reachability, reviewed tracker routing with first assignments proven by the pinned header; tests/unit/test_dispatch_pin.py (7c8dae3, 24c72ff, d6def6c, aa0061d, 504f0cd, fd878f2).

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: An already-quiet repo counted completed on effective rules alone

Read-only bypass check required; rule-unverified status, no write for a healthy repo; test_effective_protection_without_verifiable_bypasses_is_not_a_write_or_proof (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: The quiet-eligibility input test was written three times

One public default_input predicate; public is_fragment, carried_switch, parse_judgements (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: The workflow-release refusal ran through a second channel beside refused_repos

drive_pass uses refused_repos only; placement-refused repos now left alone the same way, pinned by test_a_placement_refused_repo_is_left_alone_like_a_retired_one (84cf30b, ddf277f).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: The inputs-unchanged comparison was written four ways and QuietPlans.live was too long

One input_changes and QuietPlans.unchanged; live split into helpers (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: A fourth local-URL rule

Reuses stealth.is_local (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: The notice was guarded twice

One guard, no command metadata (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: scripts/release.py no longer said what it is

Renamed scripts/release_forge.py, _fr_status folded (84cf30b).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The adoption script was tested only against fake fr output

test_real_move_checkpoint_is_accepted_after_switch (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No route test for ref= in the real clients

Route tests for gh, REST, glab and tea (7f18d59).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The fake did not record ref-scoped probes

Recorded; test_the_fakes_ref_probe_is_a_recorded_forge_call (7f18d59).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: publish_fresh against a concurrent creator untested

test_a_concurrent_creator_keeps_both_remote_refs_and_local_undo_is_checked (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: Unverified NotEnforced output untested

Covered in test_unknown_rule_reports_a_safe_cause_not_missing (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: Fail-closed evidence reads untested

test_a_strict_merged_read_refuses_what_it_cannot_prove, test_a_capped_tracking_scan_refuses_before_any_create, test_list_prs_by_head_requires_a_list_of_records (7f18d59).

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: _restart_sessions wiring untested

test_the_drivers_restart_spares_a_release_refused_repos_old_sessions (7f18d59).

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: The notice test read source comments

test_notice_is_silent_until_shipped_on_an_eligible_repo (a3915b2).

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-19T11:44:52+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: open_removal_pr refusals untested

Covered in test_removal_draft_rejects_another_open_target_or_sanitises_a_forge_failure (a3915b2).

<!-- fr:journal kind=decision scope=plan id=d-p4-r15-fix-in-scope created=2026-12-19T13:58:28+00:00 phase=4 decided_by=operator -->
### d-p4-r15-fix-in-scope · decision · p4-r15 is fixed in this PR, not filed or deferred (phase 4)

Relayed by the orchestrator (t150) after deliver refused on p4-r15: fix it in #2111. A minimal red-first correction of the hint the native move prints for opening a PR when git.pr is ask on a branch with no run: point at the existing native terminal-approval command where it is supported. No weaker gates, no automatic opening, no issue and no deferral; then the candidate walk and full CI again.

<!-- fr:journal kind=finding scope=plan id=p4-r15-resolved-2 created=2026-12-19T14:07:59+00:00 phase=4 state=fixed resolves=p4-r15 answered_by=operator -->
### p4-r15-resolved-2 · finding [fixed] · resolves p4-r15: The native move prints an fr pr create command that refuses under git.pr: ask on a branch with no run (phase 4)

Fixed in scope per decision d-p4-r15-fix-in-scope (tests a971347, fix fedbea2). Under git.pr ask the move prints a step that works with no run: repo to quiet names the native terminal-gated draft opener (fr placement move --to quiet --open-removal-pr <owner/repo>@<sha>); the copy PR (to repo) and the stealth removal PR, which have no native opener, are left to the operator with the title, body file and why fr pr create refuses; the carry branch says to add its debug journal first. Gates unchanged, nothing opens on its own. tests/unit/test_placement_move_push_gate.py::test_under_pr_ask_the_removal_to_quiet_names_the_native_draft_opener, ::test_under_pr_ask_a_pr_with_no_native_opener_is_left_to_the_operator (4), ::test_under_ask_the_carry_branch_says_to_add_its_debug_journal_first (2): 7 fail at cf267c7, pass at fedbea2; ::test_under_pr_auto_the_move_still_prints_fr_pr_create passes at both.

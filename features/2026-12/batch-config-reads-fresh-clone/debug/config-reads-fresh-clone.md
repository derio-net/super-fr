<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-config-reads-fresh-clone--config-reads-fresh-clone

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T19:57:42+00:00 -->
### repro-1 · repro · A fresh clone of a quiet repo ignores .fr/lenses.yaml and .fr/debt.yaml (v11.1.0)

Synthetic quiet repo, origin/fr-config holding both files, `git clone` with no fr-config worktree, at d0dcff48 (exactly v11.1.0). `fr lenses list` prints the five shipped lenses, without the repo's own one and with the one it disables; load_stale_days gives 14 where the file says 3. tests/unit/test_config_reads_fresh_clone.py: 19 failed, 6 passed. Also read as absent: a branch file that is not valid, stealth with no configuration clone, and a one-branch shallow clone, which cannot tell a quiet repo from a repo one.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-1 created=2026-12-22T19:57:56+00:00 -->
### ruled-out-1 · ruled-out · The placement is not misread in a full clone

config_space() answers quiet there: read_switch reads origin/fr-config. Only the file read after it goes wrong, and fr docs check (docs/load.py) reads the same clone correctly.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-22T19:58:12+00:00 -->
### root-cause-1 · root-cause · Two readers take a missing worktree for a missing file

lenses/resolve.py load_config and debt/engine.py load_stale_days ask ConfigSpace.file() for a path in the fr-config worktree and return the defaults when it is not a file, because ConfigSpace has no read of the configuration as the checkout stands: file() is only a path, at_default() only the fetched ref. docs/load.py wrote the choice between the two for itself (gh#1974), so the other two readers never got it. Fix: that read becomes ConfigSpace.text(), used by all three, and it refuses where absence cannot be told.

<!-- fr:journal kind=finding scope=debug id=fix-text-read created=2026-12-22T20:14:02+00:00 state=fixed review_scope=in -->
### fix-text-read · finding [fixed] (reviewer: in scope) · The lens, debt and docs readers share one read, ConfigSpace.text

ConfigSpace.text returns the worktree's file, or the fetched branch's when there is no configuration checkout, and refuses when absence cannot be told: no configuration space, an unreadable file, or a shallow clone without origin/fr-config. Pinned by tests/unit/test_config_reads_fresh_clone.py, which failed 19 of 25 before the fix.

<!-- fr:journal kind=finding scope=debug id=located-fresh-clone created=2026-12-22T20:14:02+00:00 state=open review_scope=out -->
### located-fresh-clone · finding [open] (reviewer: out of scope) · located() readers still take a missing fr-config worktree for no file

In a fresh quiet clone, fr.config.space.located answers a path in the missing worktree for models, trackers, plan-config, workflow and verification. A probe with .fr/models.yaml and .fr/plan-config.yaml on origin/fr-config got two paths that do not exist, so fr models reads no repo override there, silently. Workflow and verification reads also go through the trust and degradation rules (fr.config.degraded), so this needs its own fix.

<!-- fr:journal kind=review scope=debug id=review-fix created=2026-12-22T21:32:17+00:00 -->
### review-fix · review · Independent review of the fresh-clone read: fourteen in-scope findings, all fixed

FreshCloneReview9 read the final code (ffa6285d9b), the journal, the change fragment and the declared follow-up. It confirmed the fixes of d-r1 to d-r14 and raised nothing new. The fourteen were raised by the reviewers of this step's earlier dispatches, which were abandoned because their fixes changed the code, or came just before the step opened.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A non-shallow one-branch clone, including one made by the suggested `git fetch --unshallow`, still silently reads a quiet repo's lens and debt configuration as absent

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · _require_whole_clone ignores a non-zero git exit, so a git failure or non-git root reads as absent and `fr docs check` now exits 0 where it exited 2

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · `fr gate backfill` does not catch DebtConfigError, so the new shallow-clone refusal ends in a traceback

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · docs/review-lenses.md says a fresh clone reads the fetched branch, which is false under stealth, and omits the stealth error and its remedy

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · change.yaml omits that `fr docs status` and deliver's docs witness now also refuse in a shallow clone that cannot tell

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · In a shallow or one-branch clone the new debt refusal is swallowed by discharged_evidence, so `fr gate pass` comments that discharged work is still owed and `fr gate backfill --stale-days` silently omits closes

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · _require_whole_clone refuses a repo with no `origin` (shallow, or with only a global origin fetch refspec), where absence is certain and the printed remedy fails

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · A negative refspec excluding fr-config, or an explicit one-branch fetch under a wide refspec, still reads as absent, and docs/docs-currency.md says a one-branch clone always stops

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · In a worktree of a `git clone --bare` (origin url, no fetch refspec) the new refusal fires and its remedy `git remote set-branches origin '*'` exits 1 silently and changes nothing, so lens, debt and docs reads stay blocked

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · `fr debt` cuts the new refusals at 300 characters, dropping the `fetch-depth: 0` CI hint and, under stealth, the commands that create the missing configuration clone

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · _require_whole_clone ignores a fetch refspec's destination, so a worktree of a `git clone --mirror` (`+refs/*:refs/*`), which never gets origin/fr-config, still silently reads a quiet repo's lens, debt and docs configuration as absent

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · `fr lenses reset` reads .fr/lenses.yaml with its own is_file() test, so in a one-branch or shallow clone of a quiet repo it says the repo does not define a lens that fr-config does define, instead of refusing with the fetch to run

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · `fr placement convert` now fails for every stealth target with no configuration clone, because convert_check's debt comparison reads .fr/debt.yaml and reports the new refusal as a defect of fr; test_placement_convert_refuses.py and test_straggler.py fail

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-22T21:32:17+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · change.yaml omits that under stealth with no configuration clone `fr lenses` and `fr debt`, which used the defaults before, now stop with an error

Raised in the independent review; see its resolution for the fix.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A non-shallow one-branch clone, including one made by the suggested `git fetch --unshallow`, still silently reads a quiet repo's lens and debt configuration as absent

38ac279380: also refuses when origin's refspecs leave fr-config out. tests/unit/test_config_reads_fresh_clone.py, one-branch and unshallowed clones.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: _require_whole_clone ignores a non-zero git exit, so a git failure or non-git root reads as absent and `fr docs check` now exits 0 where it exited 2

38ac279380: a non-zero git exit is an error; fr docs check still refuses outside a repository. test_a_git_failure_is_not_an_absent_file, test_a_directory_git_cannot_answer_for_is_an_error.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: `fr gate backfill` does not catch DebtConfigError, so the new shallow-clone refusal ends in a traceback

38ac279380: caught, exit 2. test_backfill_refuses_an_unusable_debt_config_without_a_traceback.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: docs/review-lenses.md says a fresh clone reads the fetched branch, which is false under stealth, and omits the stealth error and its remedy

38ac279380: the page describes quiet and stealth separately, each with its remedy.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: change.yaml omits that `fr docs status` and deliver's docs witness now also refuse in a shallow clone that cannot tell

The change fragment names fr docs status and deliver.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: In a shallow or one-branch clone the new debt refusal is swallowed by discharged_evidence, so `fr gate pass` comments that discharged work is still owed and `fr gate backfill --stale-days` silently omits closes

8e15456b0e: the evidence fold passes fixed days and never reads .fr/debt.yaml. test_a_clone_that_cannot_read_the_debt_config_still_shows_a_discharge.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: _require_whole_clone refuses a repo with no `origin` (shallow, or with only a global origin fetch refspec), where absence is certain and the printed remedy fails

8e15456b0e: without remote.origin.url an absent file is absent. test_with_no_origin_an_absent_file_is_absent.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: A negative refspec excluding fr-config, or an explicit one-branch fetch under a wide refspec, still reads as absent, and docs/docs-currency.md says a one-branch clone always stops

8e15456b0e: an excluding refspec refuses, with a test. The explicit one-branch fetch cannot be told locally: the docstring and docs/docs-currency.md state that limit.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: In a worktree of a `git clone --bare` (origin url, no fetch refspec) the new refusal fires and its remedy `git remote set-branches origin '*'` exits 1 silently and changes nothing, so lens, debt and docs reads stay blocked

1fe4ed9798: the remedy is git config --replace-all, run as printed by the tests, bare clone included.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: `fr debt` cuts the new refusals at 300 characters, dropping the `fetch-depth: 0` CI hint and, under stealth, the commands that create the missing configuration clone

1fe4ed9798: fr debt prints up to 2000 characters of its own configuration error. test_fr_debt_prints_the_whole_remedy.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: _require_whole_clone ignores a fetch refspec's destination, so a worktree of a `git clone --mirror` (`+refs/*:refs/*`), which never gets origin/fr-config, still silently reads a quiet repo's lens, debt and docs configuration as absent

fea4ed8278: a refspec counts only when it stores the branch at origin/fr-config. The --mirror case of the bare-clone test.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: `fr lenses reset` reads .fr/lenses.yaml with its own is_file() test, so in a one-branch or shallow clone of a quiet repo it says the repo does not define a lens that fr-config does define, instead of refusing with the fetch to run

b3774f6d4e: reset reads through ConfigSpace.text. test_lenses_reset_does_not_deny_a_lens_it_cannot_see.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: `fr placement convert` now fails for every stealth target with no configuration clone, because convert_check's debt comparison reads .fr/debt.yaml and reports the new refusal as a defect of fr; test_placement_convert_refuses.py and test_straggler.py fail

ffa6285d9b: the comparison passes fixed days on both sides. test_placement_convert_refuses.py and test_straggler.py pass.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-22T21:32:17+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: change.yaml omits that under stealth with no configuration clone `fr lenses` and `fr debt`, which used the defaults before, now stop with an error

The change fragment names the stealth case.

<!-- fr:journal kind=finding scope=debug id=located-fresh-clone-resolved created=2026-12-22T21:32:17+00:00 state=open resolves=located-fresh-clone out_of_scope=true -->
### located-fresh-clone-resolved · finding [out-of-scope] · resolves located-fresh-clone: located() readers still take a missing fr-config worktree for no file

Not caused by this change: located() answered a path in the missing worktree on v11.1.0 too. Its workflow and verification reads go through the trust and degradation rules, so it needs its own fix and issue.

<!-- fr:journal kind=finding scope=debug id=located-fresh-clone-resolved-2 created=2026-12-22T21:52:41+00:00 state=open resolves=located-fresh-clone out_of_scope=true answered_by=operator -->
### located-fresh-clone-resolved-2 · finding [out-of-scope] · resolves located-fresh-clone: located() readers still take a missing fr-config worktree for no file

Operator's answer: leave it out of PR #2196 and file it as its own issue.

<!-- fr:journal kind=finding scope=debug id=located-fresh-clone-resolved-3 created=2026-12-22T21:53:01+00:00 state=open resolves=located-fresh-clone tracked_by=https://github.com/derio-net/super-fr/issues/2197 -->
### located-fresh-clone-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2197] · resolves located-fresh-clone: located() readers still take a missing fr-config worktree for no file

Filed at deliver as https://github.com/derio-net/super-fr/issues/2197.

<!-- fr:journal kind=decision scope=debug id=drop-post-merge-test created=2026-12-22T22:10:36+00:00 -->
### drop-post-merge-test · decision · This PR deletes one unrelated test, as every PR of the wave does

tests/integration/test_install_channels.py::test_the_wave_drivers_post_merge_installs_main_explicitly pinned the operator's post_merge setting, which is gone from fr-config (#2183), so CI failed on every PR. The orchestrator asked for exactly that deletion.

<!-- fr:journal kind=discovery scope=debug id=reopened-for-docs-wording created=2026-12-22T22:10:36+00:00 -->
### reopened-for-docs-wording · discovery · Reopened after the review for two sentences of docs/docs-currency.md

CI's site-build refused two 27-word sentences (limit 25). d56b14bb8e splits them, with no change of meaning and no code change. The follow-up declaration is unchanged.

<!-- fr:journal kind=review scope=debug id=review-renewed created=2026-12-22T22:13:06+00:00 -->
### review-renewed · review · Renewed independent review at d56b14bb8e found one gap in the release note

FreshCloneReview10 read the whole diff, checked the two shortened sentences and the resolutions of d-r1 to d-r14 against the code, and raised d-r15, on the change fragment only. No code defect. d-r15's fix was not re-reviewed.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-22T22:13:06+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · change.yaml omits that fr gate backfill without --stale-days now also stops with exit 2

It reads .fr/debt.yaml through debt.engine.compute, so the new refusal reaches it.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-22T22:13:06+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: change.yaml omits that fr gate backfill without --stale-days now also stops with exit 2

The change fragment names fr gate backfill.

<!-- fr:journal kind=discovery scope=debug id=reopened-for-merge created=2026-12-22T23:05:13+00:00 -->
### reopened-for-merge · discovery · Reopened to merge origin/main 7e1b27b28a

3f4cbbf5eb merges main. The four conflicts were review stamps only and keep the notes of both sides; the docs/reference/cli.md line is the one agreed with PR #2193, byte for byte. Main adds no caller of the changed readers. 443 focused tests pass on the merged tree. The follow-up declaration is unchanged.

<!-- fr:journal kind=review scope=debug id=review-merged created=2026-12-22T23:07:37+00:00 -->
### review-merged · review · Independent review of the merged diff at 3f4cbbf5eb found one overclaim in the release note

FreshCloneReview11 re-ran the merge, compared both parents, read what main brought and traced the callers of the refusing reads. It raised d-r16, on the change fragment only. No code defect. d-r16's fix was not re-reviewed.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-22T23:07:37+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · change.yaml says all the listed commands used the defaults before, which is false for some

Under stealth with no configuration clone fr docs, deliver and fr lenses status and check already stopped, as did fr docs check in a shallow clone.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-22T23:07:37+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: change.yaml says all the listed commands used the defaults before, which is false for some

The fragment says some of them used the defaults before.

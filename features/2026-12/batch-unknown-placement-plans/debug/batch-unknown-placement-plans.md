<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-unknown-placement-plans--batch-unknown-placement-plans

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T12:54:52+00:00 -->
### repro-1 · repro · An unnamed placement validates the product's plans

Fixture: a git repo with a header-less plan in each of docs/fr/plans, docs/fr/implemented/plans and docs/fr/archived-plans, plus refs/remotes/origin/fr-config or refs/remotes/origin/fr. With no fr, an fr that crashes, exits 2 without a refusal, or answers nothing, scripts/validate-plans.sh exits 1 naming all three plans. The bundled copy does the same. Valid stale plans would exit 0, a green check on the wrong files.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T12:55:13+00:00 -->
### cause-1 · root-cause · The repo literals are applied to any missing directory answer, whatever the placement

validate-plans.sh fills FR_PLANS_DIR, FR_ARCHIVED_PLANS_DIR and FR_LEGACY_ARCHIVED_PLANS_DIR with docs/fr literals whenever fr named none, because the := defaults do not look at FR_PLACEMENT_SEEN. #2064 exempted one combination only: quiet or stealth, and the live plans directory. So an unknown placement still reads all three, and a known quiet or stealth, for which fr prints no archive directory, still reads both archives. One cause: the literals belong to the repo placement (named repo, or unnamed with no configuration branch fetched).

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T12:59:07+00:00 state=fixed -->
### fix-1 · finding [fixed] · The docs/fr literals apply only under the repo placement

scripts/validate-plans.sh (c23ba888fd) fills the three plans directories with docs/fr literals only when the placement is repo, or unnamed with no configuration branch fetched. Under any other placement a directory fr did not name is not read. An unknown placement prints one line naming the ref and exits 0, as the old plan-config file does. The bundled copy is byte-identical. Tests in tests/unit/test_validate_plans_paths_read.py (5182daa304) ran first and failed 24 of 53; they cover both copies, both refs, a missing fr, a crash, an unclassified exit 2, an empty answer, quiet and stealth with and without a feature, repo, a refusal, and a named file.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-1 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### earlier-pass-1 · finding [open] (reviewer: in scope) · Outside a git repo fr answers FR_PLACEMENT=none, and the fix then validated no plans, silently, with exit 0

Raised as d-r1 by ValidatorReview in an earlier, reissued pass. Regression of c23ba888fd: the literals applied only to an unnamed or repo placement. No test covered none.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-2 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### earlier-pass-2 · finding [open] (reviewer: in scope) · The unknown-placement notice names fr settings paths, a usage error without --shell or --json

Raised as d-r2 by ValidatorReview in an earlier, reissued pass. scripts/validate-plans.sh, the notice line. The user never sees why the placement is unknown.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-3 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### earlier-pass-3 · finding [open] (reviewer: in scope) · Exported plans directory variables bring stale product plans back under unknown, quiet or stealth

Raised as d-r3 by ValidatorReview in an earlier, reissued pass. FR_PLANS_DIR and the two archive variables were never cleared before fr's answer is read. Older than the fix, but the fix left it open.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-4 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### earlier-pass-4 · finding [open] (reviewer: in scope) · The fr validate plans help says no FILE validates every plan under docs/fr/ and 0 means valid

Raised as d-r4 by ValidatorReview in an earlier, reissued pass. packages/fr/src/fr/commands/validate_cmd.py.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-5 created=2026-12-22T13:22:24+00:00 state=open review_scope=out -->
### earlier-pass-5 · finding [open] (reviewer: out of scope) · A stealth workspace with no usable fr still validates the product's plans

Raised as d-r5 by ValidatorReview in an earlier, reissued pass. scripts/validate-plans.sh calls a placement unknown only when the product has origin/fr-config or origin/fr. Stealth leaves neither there; the workspace records stealth in its .fr-isolation marker, which the script does not read. Reproduced with a marker saying placement stealth, no refs and no fr: the product plan was validated. Older than #2071's fix.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-6 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### earlier-pass-6 · finding [open] (reviewer: in scope) · The PATHS_REFUSAL_PREFIX docstring still says validate-plans.sh falls back to the repo literals on any other failure

Raised as d-r6 by ValidatorReview2 in an earlier, reissued pass. packages/fr/src/fr/commands/settings_cmd.py. No longer true once a configuration branch was fetched.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-7 created=2026-12-22T13:22:24+00:00 state=open review_scope=out -->
### earlier-pass-7 · finding [open] (reviewer: out of scope) · An exported FR_PLAN_CONFIG_FILE still selects the plan format when fr gives no answer

Raised as d-r7 by ValidatorReview2 in an earlier, reissued pass. scripts/validate-plans.sh assigns the variable only when it is empty, so a caller's exported value picks the format rules. In a fixture with no fr, another repo's config made a valid filename fail as malformed. Older than #2071's fix; it does not affect which plans are read.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-8 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### earlier-pass-8 · finding [open] (reviewer: in scope) · FR_PLACEMENT=none was trusted as outside a git repo even with a configuration branch fetched

Raised as d-r8 by ValidatorReview3 in an earlier, reissued pass. fr also answers none when its own git lookup fails or the toplevel is known only through GIT_DIR, so stale product plans were still validated.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-22T13:22:24+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · When git cannot read the checkout, the ref probe's error counts as no configuration branch, so product plans are validated

Reproduced by the reviewer with dubious ownership and with an unreachable worktree git directory. The base script behaves the same way.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-22T13:22:24+00:00 -->
### review-1 · review · Independent review of the fix at 8b5027c040 and of the followup declaration

Four passes, each by a fresh reviewer, as fr reissues the review when the code changes. ValidatorReview read c23ba888fd and raised d-r1 to d-r5; ValidatorReview2 read 3f16e9bdf5 and raised d-r6 and d-r7; ValidatorReview3 read d686287a48 and raised d-r8; ValidatorReview4 read the final head 8b5027c040, confirmed the earlier fixes and raised d-r9, low and non-blocking. All agreed with the followup none declaration.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-1-resolved created=2026-12-22T13:22:24+00:00 state=fixed resolves=earlier-pass-1 -->
### earlier-pass-1-resolved · finding [fixed] · resolves earlier-pass-1: Outside a git repo fr answers FR_PLACEMENT=none, and the fix then validated no plans, silently, with exit 0

ee3fdf3f6a: none reads the literals again. test_outside_a_git_repo_the_directory_s_own_plans_are_read failed first, on both copies.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-2-resolved created=2026-12-22T13:22:24+00:00 state=fixed resolves=earlier-pass-2 -->
### earlier-pass-2-resolved · finding [fixed] · resolves earlier-pass-2: The unknown-placement notice names fr settings paths, a usage error without --shell or --json

ee3fdf3f6a: the notice names fr settings paths --shell --no-create, which was run and exits 0.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-3-resolved created=2026-12-22T13:22:24+00:00 state=fixed resolves=earlier-pass-3 -->
### earlier-pass-3-resolved · finding [fixed] · resolves earlier-pass-3: Exported plans directory variables bring stale product plans back under unknown, quiet or stealth

ee3fdf3f6a: the three variables are unset before fr's answer is read. test_exported_directory_variables_do_not_bring_the_product_plans_back failed first, under unknown and quiet, on both copies.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-4-resolved created=2026-12-22T13:22:24+00:00 state=fixed resolves=earlier-pass-4 -->
### earlier-pass-4-resolved · finding [fixed] · resolves earlier-pass-4: The fr validate plans help says no FILE validates every plan under docs/fr/ and 0 means valid

ee3fdf3f6a: the help says which directories are read and what 0, 1 and 2 mean.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-5-resolved created=2026-12-22T13:22:24+00:00 state=open resolves=earlier-pass-5 out_of_scope=true -->
### earlier-pass-5-resolved · finding [out-of-scope] · resolves earlier-pass-5: A stealth workspace with no usable fr still validates the product's plans

Not caused by this change and outside #2071, which is about a fetched configuration branch. Filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-6-resolved created=2026-12-22T13:22:24+00:00 state=fixed resolves=earlier-pass-6 -->
### earlier-pass-6-resolved · finding [fixed] · resolves earlier-pass-6: The PATHS_REFUSAL_PREFIX docstring still says validate-plans.sh falls back to the repo literals on any other failure

d686287a48: the docstring gives both outcomes.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-7-resolved created=2026-12-22T13:22:24+00:00 state=open resolves=earlier-pass-7 out_of_scope=true -->
### earlier-pass-7-resolved · finding [out-of-scope] · resolves earlier-pass-7: An exported FR_PLAN_CONFIG_FILE still selects the plan format when fr gives no answer

Not caused by this change; it concerns the plan format, not which plans are read. Filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-8-resolved created=2026-12-22T13:22:24+00:00 state=fixed resolves=earlier-pass-8 -->
### earlier-pass-8-resolved · finding [fixed] · resolves earlier-pass-8: FR_PLACEMENT=none was trusted as outside a git repo even with a configuration branch fetched

8b5027c040: none is read as an unnamed placement, so the ref check applies. The fr-sees-no-repo cases failed first, on both copies and both refs.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-22T13:22:24+00:00 state=refuted resolves=d-r9 -->
### d-r9-resolved · finding [refuted] · resolves d-r9: When git cannot read the checkout, the ref probe's error counts as no configuration branch, so product plans are validated

True of the script, but not a defect to fix here. #2071 is about a configuration branch the script can see was fetched; with git unable to read the checkout it cannot tell. The proposed fix would call every such checkout unknown, so a repo-placement repo in a container with an ownership mismatch and no fr would stop validating its plans and exit 0. The batch requires normal repo behaviour to be kept. The base script behaves the same way.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-5-resolved-2 created=2026-12-22T13:27:36+00:00 state=open resolves=earlier-pass-5 out_of_scope=true answered_by=operator -->
### earlier-pass-5-resolved-2 · finding [out-of-scope] · resolves earlier-pass-5: A stealth workspace with no usable fr still validates the product's plans

The operator chose on 2026-12-22 to leave this out of the PR for #2071 and file it as a follow-up issue.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-7-resolved-2 created=2026-12-22T13:27:55+00:00 state=open resolves=earlier-pass-7 out_of_scope=true answered_by=operator -->
### earlier-pass-7-resolved-2 · finding [out-of-scope] · resolves earlier-pass-7: An exported FR_PLAN_CONFIG_FILE still selects the plan format when fr gives no answer

The operator chose on 2026-12-22 to leave this out of the PR for #2071 and file it as a follow-up issue.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-5-resolved-3 created=2026-12-22T13:28:32+00:00 state=open resolves=earlier-pass-5 tracked_by=https://github.com/derio-net/super-fr/issues/2163 -->
### earlier-pass-5-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2163] · resolves earlier-pass-5: A stealth workspace with no usable fr still validates the product's plans

Filed at deliver as https://github.com/derio-net/super-fr/issues/2163.

<!-- fr:journal kind=finding scope=debug id=earlier-pass-7-resolved-3 created=2026-12-22T13:28:32+00:00 state=open resolves=earlier-pass-7 tracked_by=https://github.com/derio-net/super-fr/issues/2164 -->
### earlier-pass-7-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2164] · resolves earlier-pass-7: An exported FR_PLAN_CONFIG_FILE still selects the plan format when fr gives no answer

Filed at deliver as https://github.com/derio-net/super-fr/issues/2164.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-22T13:57:04+00:00 -->
### review-2 · review · Renewed independent review of f5271c0320 and of the followup declaration

ValidatorReview5 read 3332f956e722..f5271c0320 and raised no finding. It agreed with the followup none declaration and with the reasoning that refuted d-r9. The review was renewed because a docs sentence and the change fragment moved after 8b5027c040.

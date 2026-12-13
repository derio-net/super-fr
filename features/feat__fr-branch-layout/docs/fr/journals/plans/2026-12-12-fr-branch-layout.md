<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=plan id=slow-frozen-lookup created=2026-12-13T08:17:57+00:00 phase=3 -->
### slow-frozen-lookup · discovery · fr starts one git log for each feature to find its frozen commit: about 70 s for 614 features here, and one command asks several times (phase 3)

Measured 2026-12-13; one pass over the history takes 0.76 s. Phase 3 replaces it.

<!-- fr:journal kind=discovery scope=plan id=frozen-lookup-2024 created=2026-12-13T11:17:29+00:00 phase=3 -->
### frozen-lookup-2024 · discovery · Reuse #2024's RefHistory and frozen_commits: slow-frozen-lookup's method is wrong (phase 3)

slow-frozen-lookup proposed one git log --name-only pass. That lists no file for a merge commit and differs from git's path walk, and the conversion creates a merge. PR #2026 landed fr.placement.refhistory.RefHistory and merged.frozen_commits, held to git on random histories. Phase 3 extends them to features/<month>/<name> and tests them on a converted branch.

<!-- fr:journal kind=discovery scope=plan id=rehearsal-compares-text created=2026-12-13T11:17:32+00:00 phase=6 -->
### rehearsal-compares-text · discovery · The op rehearse-conversion diffs text output of 9.2.5 and the new fr (phase 6)

Any wording change would fail it. Phase 6 makes the op and the real-copy scenario compare row ids with their statuses, debt keys and gates instead of printed text, and runs the op's commands once against a throwaway mirror. Also check that the real-copy scenario can run in CI: it needs the network and the newest unconverted commit.

<!-- fr:journal kind=discovery scope=plan id=epic-key-dangles created=2026-12-13T11:27:21+00:00 phase=8 -->
### epic-key-dangles · discovery · The spec's epic key dangles until the op epic-s6 adds S6 (phase 8)

epic/check.py reports spec-link-dangling for a spec key whose sub-project the epic lacks, so from the commit that adds 'epic: metadata-off-product-branch#S6' any fr epic save that leaves S6 out is refused. The key has to be in before the merge, because the spec freezes then. Add it in the last commit of phase 8, and say so in the PR body, so the window is short.

<!-- fr:journal kind=discovery scope=plan id=month-is-the-history-top created=2026-12-13T11:27:24+00:00 phase=3 -->
### month-is-the-history-top · discovery · RefHistory already reads features/<month>/<name>: pass features/<month> as its top (phase 3)

RefHistory.shown and last take (top, entry) and group a diff by the first path part below top. With top 'features/2026-12' and entry '<name>' nothing in refhistory.py has to change; only merged.frozen_commits and its callers split the path. One diff-tree runs for each month, not for each feature.

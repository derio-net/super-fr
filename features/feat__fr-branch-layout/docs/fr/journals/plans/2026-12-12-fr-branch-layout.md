<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=plan id=slow-frozen-lookup created=2026-12-13T08:17:57+00:00 phase=3 -->
### slow-frozen-lookup · discovery · fr starts one git log for each feature to find its frozen commit: about 70 s for 614 features here, and one command asks several times (phase 3)

Measured 2026-12-13; one pass over the history takes 0.76 s. Phase 3 replaces it.

<!-- fr:journal kind=discovery scope=plan id=frozen-lookup-2024 created=2026-12-13T11:17:29+00:00 phase=3 -->
### frozen-lookup-2024 · discovery · Reuse #2024's RefHistory and frozen_commits: slow-frozen-lookup's method is wrong (phase 3)

slow-frozen-lookup proposed one git log --name-only pass. That lists no file for a merge commit and differs from git's path walk, and the conversion creates a merge. PR #2026 landed fr.placement.refhistory.RefHistory and merged.frozen_commits, held to git on random histories. Phase 3 extends them to features/<month>/<name> and tests them on a converted branch.

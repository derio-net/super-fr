<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-facts--batch-release-facts

<!-- fr:journal kind=repro scope=debug id=repro-2085 created=2026-12-24T20:40:34+00:00 -->
### repro-2085 · repro · A squash merged by the forge without (#N) is absent from the driver's release facts

`logged_prs` (packages/fr/src/fr/triage/release_facts.py) keeps a first-parent commit only when its subject matches `(#N)` or `Merge pull request #N`; any other commit is skipped and sets no `unknown`. GitHub's `commits/<sha>/pulls` names the PR for each of 14 recent first-parent commits checked, and none for release commits.

<!-- fr:journal kind=repro scope=debug id=repro-2217 created=2026-12-24T20:40:46+00:00 -->
### repro-2217 · repro · The release check refused v11.2.1 on 2026-12-24 (issue #2217)

"its recorded inputs give 11.3.0, not 11.2.1". `merged_facts` (scripts/release_forge.py) lists PRs with `merged:>=<commit date of the last final>`. Release v11.2.0's commit is dated 23:50:17Z, before its train landed; PR #2199, shipped in v11.2.0, reads mergedAt 00:18:50Z. So its minor fragment was counted again. The driver counts by commit range and gave 11.2.1.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-2088 created=2026-12-24T20:41:02+00:00 -->
### ruled-2088 · ruled-out · #2088 as filed no longer hides a numbered PR

scripts/release.py is gone; `logged_pr_dates` moved to scripts/release_forge.py. Its skip now needs the bot name AND `release_subject_version`, a full match of `release: vX.Y.Z`, which no subject with `(#N)` passes. The skip is dead for numbered landings, but it would hide an unnumbered PR landing named like a release.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-landing-record created=2026-12-24T20:41:17+00:00 -->
### hyp-landing-record · hypothesis · The queue's own rebase landings need a landing record: false under train

`queue.release: train` needs `queue.land: push`, and `landing_refusal`/`land_push` allow only merge commits there, whose subject names the PR (queue_slot.py). A squash or rebase therefore comes only from the forge, whose commit-to-PR record is the landing record.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-24T20:47:27+00:00 -->
### root-cause · root-cause · Release membership is read from commit titles and dates, not from the commits

The driver (`release_facts.logged_prs`) and the release check (`release_forge.merged_facts`) each decide which PRs landed since the last final from a proxy: a `(#N)` in the subject, and `merged:>=<release commit date>`. An unnumbered landing is missed (#2085), and a PR the last final shipped is counted again when the forge dates its merge after the release commit (#2217). The forge's commit-to-PR record over the commits after the final tag answers both.

<!-- fr:journal kind=finding scope=debug id=f-env created=2026-12-24T20:47:50+00:00 state=open -->
### f-env · finding [open] · Git reads in release_check.py, changes.py and check-change-fragment.py inherit the forge token (#2109)

They call subprocess.run without env=, in jobs that set GH_TOKEN.

<!-- fr:journal kind=finding scope=debug id=f-typed created=2026-12-24T20:48:06+00:00 state=open -->
### f-typed · finding [open] · The train's release decision ignores a run's published obligations

`queue_release._Forge` has no `lifecycle_waits`, so `release_status` reads none; the release check reads them (`lifecycleWaits`) and would refuse the final the driver landed.

<!-- fr:journal kind=decision scope=debug id=scope-abc created=2026-12-24T20:48:47+00:00 -->
### scope-abc · decision · One PR fixes three causes

Asked with the question tool before any fix, as the batch rule requires; the answer was "A+B+C", follow-up "none". A: release membership (#2085, #2088, the #2217 refusal). B: git reads that inherit the forge token (#2109). C: the driver ignores a run's published obligations, which the check reads.

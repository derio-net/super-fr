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

<!-- fr:journal kind=finding scope=debug id=f-membership created=2026-12-24T20:59:37+00:00 state=fixed review_scope=in -->
### f-membership · finding [fixed] (reviewer: in scope) · Both sides now read which PRs landed from the commits after the last final

For each first-parent commit after the tag, the PRs the forge says it merged into the default branch, else the one its subject names (`release_facts.release_inputs`, `release_forge.landed_prs`). A failed read makes the gate state unknown. The check also drops a listed PR whose merge commit is not after the tag.

Pinned by `test_a_landing_whose_commit_names_no_pr_is_the_pr_the_forge_names`, `test_the_forges_pr_wins_over_another_number_in_the_subject`, `test_a_landing_is_the_pr_the_forge_names_for_its_commit` and `test_only_a_pr_merged_after_the_last_final_and_in_this_checkout_is_counted`, each failing first.

Replayed on the real refused tip 51b9e70bae with the forge's own answers: main says "its recorded inputs give 11.3.0, not 11.2.1" over six PRs, this branch counts #2215 alone and accepts 11.2.1.

<!-- fr:journal kind=finding scope=debug id=f-env-resolved created=2026-12-24T20:59:37+00:00 state=fixed resolves=f-env -->
### f-env-resolved · finding [fixed] · resolves f-env: Git reads in release_check.py, changes.py and check-change-fragment.py inherit the forge token (#2109)

One `scripts/forge_env.py` holds the credential-free environment; every git read in release_check.py, changes.py and check-change-fragment.py uses it. `gh` calls and the tag push keep the token. Pinned by a spy on every subprocess in test_release_check.py, test_changes_clean_layout.py and test_change_fragment_gate.py.

<!-- fr:journal kind=finding scope=debug id=f-typed-resolved created=2026-12-24T20:59:37+00:00 state=fixed resolves=f-typed -->
### f-typed-resolved · finding [fixed] · resolves f-typed: The train's release decision ignores a run's published obligations

`release_inputs` reads `lifecycle_waits` for the landed PRs and the slot's, and `queue_release._Forge` hands them to `release_status`. A failed read is unknown. Pinned by `test_typed_obligations_hold_the_release_whatever_the_labels` and `test_typed_obligations_that_cannot_be_read_make_the_gate_state_unknown`.

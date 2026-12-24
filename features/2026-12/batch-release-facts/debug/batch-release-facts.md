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

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-24T21:32:34+00:00 -->
### review-1 · review · Three independent reviews, the last at da268f0519 with every answer holding and no new finding

ReleaseFactsReview read ab0dcc9e49 and raised d-r1 to d-r4. ReleaseFactsReview2 read the answers at d08bb5df61 and raised d-r5 to d-r9. ReleaseFactsReview3 read da268f0519, found that all nine answers hold, and raised nothing new. Each reviewer found no path where a gated PR is dropped and a final gets tagged, and each judged the follow-up declaration "none" right. The first two dispatches were abandoned because their answers changed the product code.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · fr docs check failed, five pages covering the changed files were neither edited nor stamped

docs/exit-gates-release-walk.md, docs/explainers/fr-exit-gates.md, docs/explainers/fr-triage.md, docs/explainers/index.md, docs/fr-writer-trust.md.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · The real base mapping was untested on both backends, and the driver read a missing base as not landed here

An unnumbered squash would be missed again if the forge answered without a base; the check refuses the same payload.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Membership still differs for a PR merged off the first-parent line

The check keeps a listed PR whose merge commit is anywhere in tag..HEAD; the driver sees first-parent commits only. The newest 900 and oldest 100 PRs of this repo hold no such case.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Under forge.api rest the first answer to d-r4 let the driver count a stale fork fragment

The REST by-head read lists no fork PR, so the earlier PR that owned the fragment was not seen.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · A merged PR whose fork was deleted had an empty owner in the driver but a real one in the check

GitHub returns no head repository then, but still names the owner.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · AGENTS.md and the landed_prs docstring said the check always refuses on a PR merged off the first-parent line

It refuses only when that PR holds the final, changes the number or cannot be read.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-24T21:32:34+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · No test pinned the owner field on the gh backend's by-head read

Losing the field would have passed every test.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-24T21:32:34+00:00 state=open review_scope=out -->
### d-r4 · finding [open] (reviewer: out of scope) · The driver's PR record named no head owner, so a fork PR's fragment was counted by the check but not by the driver

Read from the code, not run. It predates this change.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-24T21:32:34+00:00 state=open review_scope=out -->
### d-r9 · finding [open] (reviewer: out of scope) · The driver's earlier merges included PRs merged into other branches, the check's only main

A fragment could be stale for the driver and fresh for the check. It predates this change.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: fr docs check failed, five pages covering the changed files were neither edited nor stamped

fr-exit-gates.md says how the landed PRs are read; the other four pages are stamped in .docs-reviews/fix-batch-release-facts.yaml. The check passes.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: The real base mapping was untested on both backends, and the driver read a missing base as not landed here

A merged record with no base makes the gate state unknown (test_a_pr_with_no_base_branch_makes_the_gate_state_unknown), and test_a_commits_prs_name_the_branch_they_merge_into covers both backends.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Membership still differs for a PR merged off the first-parent line

AGENTS.md and landed_prs state the difference. It stays on purpose, because the driver has no cheap read of such a PR, and dropping it from the check would let a gated PR through.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: The driver's PR record named no head owner, so a fork PR's fragment was counted by the check but not by the driver

Asked with the question tool, the operator chose to fix it here. The owner comes from the by-head read that lists the PR (test_a_forks_fragment_is_counted_under_its_owner). Under forge.api rest that read lists no fork PR, so a fork's fragment stays uncounted there, as before.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Under forge.api rest the first answer to d-r4 let the driver count a stale fork fragment

No owner is named unless the by-head read lists the landed PR itself (test_a_fork_whose_prs_the_backend_cannot_list_names_no_owner).

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: A merged PR whose fork was deleted had an empty owner in the driver but a real one in the check

The by-head read still names a deleted fork's owner; both cases are parameters of test_a_forks_fragment_is_counted_under_its_owner.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: AGENTS.md and the landed_prs docstring said the check always refuses on a PR merged off the first-parent line

Both now say the check refuses when that PR holds the final or changes the number.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: No test pinned the owner field on the gh backend's by-head read

test_list_prs_by_head_lists_every_state_for_the_branch requires headRepositoryOwner and baseRefName.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-24T21:32:34+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: The driver's earlier merges included PRs merged into other branches, the check's only main

Asked with the question tool, the operator chose to fix it here. Earlier merges are filtered to the default branch (test_an_earlier_merge_into_another_branch_stales_no_fragment).

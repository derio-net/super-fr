<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-index-refresh--epic-index-refresh

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-22T20:00:15+00:00 -->
### repro · repro · v11.1.0 refuses to refresh an index after a saved chart edit

Reproduced on d0dcff48f5 (release v11.1.0) with disposable fixtures: a local bare remote, the quiet placement and an in-memory forge. Publish the chart, save an edit of its brief to fr, then run 'fr epic publish demo --yes'. It exits 2 with 'reconcile the changed epic index before publishing', diffing the new brief against the published one. A new unmerged chart under repo fails the same way after a committed edit. Three new tests fail; the two that pin refusal of outside edits and unknown prior versions already pass.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-22T20:00:30+00:00 -->
### root-cause · root-cause · The drift guard knows only the current chart and the current authority

fr.epic.index._drift accepts a block equal to the checkout's render or to the render of the fetched authority. Under quiet a save makes both the new version, so no accepted value is the version last published, and fr never consults the one durable record of it: the committed history of the chart. An fr-written index and an outside edit then look the same. Direction: when neither matches, accept the block only if it equals, byte for byte, the render of an earlier committed revision of this chart, in the history of the version being published (the fetched fr tip under quiet, HEAD under repo). Everything else still refuses.

<!-- fr:journal kind=finding scope=debug id=fix-superseded created=2026-12-22T20:14:50+00:00 state=fixed review_scope=in -->
### fix-superseded · finding [fixed] (reviewer: in scope) · An index that holds an earlier saved chart can be refreshed

When the index matches neither the chart nor the fetched authority, fr.epic.publish.Source.superseded renders every committed version of this chart in the history of the version being published and accepts only a byte-for-byte match. The preview and fr epic check (index-behind) name that commit. A shallow or unreadable history refuses with the reason, never as "no match". Every other block is still refused, and the message names the recovery. The re-read just before the write still refuses an edit made after the preview. Under repo the new version must be committed first.

Failing first, on v11.1.0: test_saved_quiet_edits_refresh_the_published_index, test_edit_between_preview_and_refresh_is_kept and test_unmerged_repo_chart_refreshes_only_from_its_own_committed_history in tests/unit/test_epic_publish.py. The scenario epics-quiet.sh covers the refresh and the refusal through the CLI.

<!-- fr:journal kind=decision scope=debug id=moved-chart-refuses created=2026-12-22T20:14:50+00:00 -->
### moved-chart-refuses · decision · A moved chart refuses instead of being followed

The published block links to the file it was rendered from, so after a move no version can match byte for byte. Publication shipped in v10.1.0 together with the present quiet paths, so no published quiet index names an older path. Refusing is the safe answer, and the guide gives the recovery.

<!-- fr:journal kind=finding scope=debug id=first-round-1 created=2026-12-22T20:27:48+00:00 state=open review_scope=in -->
### first-round-1 · finding [open] (reviewer: in scope) · The check of a closed epic claims a history search it did not make and names a recovery that refuses

EpicRefreshReview, first round, its d-r1: superseded() returns None for an archived epic without reading history, yet the drift message says the block matches no saved version and recommends fr epic render, which exits 2 for a closed epic.

<!-- fr:journal kind=finding scope=debug id=first-round-2 created=2026-12-22T20:27:48+00:00 state=open review_scope=in -->
### first-round-2 · finding [open] (reviewer: in scope) · The history read inherits log.diffMerges and log.showRoot

EpicRefreshReview, first round, its d-r2: with log.diffMerges=combined and a merge that wrote its own version, a legitimate refresh exits 2 with "too many values to unpack"; off, and log.showRoot=false, silently miss versions. All fail closed.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-22T20:27:48+00:00 -->
### review-1 · review · Two independent rounds; two findings, both fixed

EpicRefreshReview raised two findings (recorded as first-round-1 and first-round-2), both in scope and both fixed. fr then reissued the review, because the fixes changed the code. EpicRefreshReview2 reviewed the whole diff with both fixes and raised none. Neither round found a case where an outside edit is overwritten, and both accepted the follow-up declaration of none.

<!-- fr:journal kind=finding scope=debug id=first-round-1-resolved created=2026-12-22T20:27:48+00:00 state=fixed resolves=first-round-1 -->
### first-round-1-resolved · finding [fixed] · resolves first-round-1: The check of a closed epic claims a history search it did not make and names a recovery that refuses

A closed epic's index gets its own message, with the diff and without the history claim or the render advice. Pinned by test_archived_chart_checks_original_link_but_still_rejects_drift.

<!-- fr:journal kind=finding scope=debug id=first-round-2-resolved created=2026-12-22T20:27:48+00:00 state=fixed resolves=first-round-2 -->
### first-round-2-resolved · finding [fixed] · resolves first-round-2: The history read inherits log.diffMerges and log.showRoot

The history is read with rev-list and diff-tree, which no log.* setting changes. Pinned by test_a_version_written_by_a_merge_is_found_under_any_git_config, which failed for combined and off first.

<!-- fr:journal kind=decision scope=debug id=post-merge-test created=2026-12-22T21:11:17+00:00 -->
### post-merge-test · decision · Delete the test that pinned post_merge

After the review, CI failed on every PR in tests/integration/test_install_channels.py, because the operator removed post_merge from fr-config (#2183). The orchestrator asked each PR of the wave to delete exactly that test. The other commit after the review only splits long sentences in docs/epics.md for the writing-standards check. Neither changes the fix or the follow-up declaration.

<!-- fr:journal kind=finding scope=debug id=third-round-1 created=2026-12-22T21:19:59+00:00 state=open review_scope=in -->
### third-round-1 · finding [open] (reviewer: in scope) · The message and the guide leave out a changed link as a cause of drift

EpicRefreshReview3, third round, its d-r1: the block holds a link made of the host, the repository, the default branch and the chart path, so after a rename an untouched block matches no version. The guide listed exactly four causes and the message three. The refusal itself is safe.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-22T21:19:59+00:00 -->
### review-2 · review · Review renewed on the final code; one finding, fixed

After the first review the branch gained a docs commit and the deletion of the post_merge test, so the review ran again. EpicRefreshReview3 raised one finding (recorded as third-round-1), in scope and fixed. EpicRefreshReview4 reviewed the whole diff with that fix at 7311a61783, and the follow-up declaration, and raised none.

<!-- fr:journal kind=finding scope=debug id=third-round-1-resolved created=2026-12-22T21:19:59+00:00 state=fixed resolves=third-round-1 -->
### third-round-1-resolved · finding [fixed] · resolves third-round-1: The message and the guide leave out a changed link as a cause of drift

The message and the guide name the changed link (chart moved, repository or default branch renamed). Pinned by test_renamed_default_branch_refuses_and_names_the_changed_link.

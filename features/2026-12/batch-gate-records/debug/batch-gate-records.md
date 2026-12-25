<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-gate-records--batch-gate-records

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-24T20:41:06+00:00 -->
### repro · repro · All four defects reproduced on main at e28aeaaeb8 by failing tests

- #2214: tests/unit/test_gate_records.py: a feature of 2026-02 with a recorded merge; the pass went to features/2026-12/x/after-merge/.
- #2223: same file: a ticketed (schema 2) return whose tracked record is named through the product worktree and `..` ends in ValueError from run/boundary.py prepare. A schema 1 run does not show it.
- #2207: tests/unit/test_run_observed_omp.py: the wording for several children gives no dispatch at all.
- #2216: test_plan_steps reads `None: ...` as one step and declares_nothing_to_walk answers False; nothing before deliver says so.

<!-- fr:journal kind=root-cause scope=debug id=root-causes created=2026-12-24T20:41:24+00:00 -->
### root-causes · root-cause · Four independent root causes, not one

- #2214: _record_in_ledger asks feature_for_branch, the question of a writer about to start a feature. It looks at unmerged features only and otherwise names a new directory; after the merge was recorded that is always the wrong one. ops/placement_writes.py asks it twice more.
- #2216: the accepted declaration is one prefix (Nothing to walk) and no check before delivery refuses other prose.
- #2207: OmpFile.dispatches finds children by the text of a one-child result; omp words several children differently. The children are also in details.progress, equal to the text in all 363 results of this host's sessions.
- #2223: _resolve_with_record checks the resolved path and then passes the path as typed; boundary.prepare compares it with relative_to.

<!-- fr:journal kind=decision scope=debug id=scope-answers created=2026-12-24T20:44:05+00:00 decided_by=operator -->
### scope-answers · decision · Fix all five in one PR; refuse a None Test Plan before delivery; no follow-up steps

Asked at the batch's stop for more than one root cause. The operator chose: all four issues in this one PR plus the unpushed-amendment defect from the comment on #2214, if it reproduces; #2216 as the issue proposes (refused before delivery with the accepted form printed, merged specs keep --na); nothing to change or check before merge or after landing.

<!-- fr:journal kind=finding scope=debug id=fix-2214 created=2026-12-24T21:19:57+00:00 state=fixed -->
### fix-2214 · finding [fixed] · A gate pass is recorded in the feature whose merge the PR is

fr.placement.ledger.feature_of_pr matches the PR's number, merge commit or head against each feature of the branch; fr gate pass asks before any write and refuses, naming --run. The gate walker's order skip uses the stage's own directory. A directory of records alone is named by fr validate artifacts and withholds no row (CleanLayout.records_alone), unless it ever held anything else. Tests: tests/unit/test_gate_records.py, tests/unit/test_clean_gate_facts.py. Checked read-only on this repo's fr branch: PR #1820 gives 2026-11-epics-kind-and-verbs.

<!-- fr:journal kind=finding scope=debug id=fix-unpushed-base created=2026-12-24T21:19:57+00:00 state=fixed -->
### fix-unpushed-base · finding [fixed] · An amendment committed and never pushed counts in the next base

fr.placement.ledger.with_unpushed adds what only this checkout holds to the pushed fragment, and the writer folds that. Reproduced first: the row read contested. Test: test_an_amendment_committed_and_never_pushed_counts_in_the_next_base.

<!-- fr:journal kind=finding scope=debug id=fix-2216 created=2026-12-24T21:19:57+00:00 state=fixed -->
### fix-2216 · finding [fixed] · A Test Plan that is neither steps nor the declaration is refused before delivery

fr.spec.test_plan_refusal, asked at brainstorm, spec-review, deliver and by fr plan self-review; it prints the accepted form. The close-out rule did not change, so a merged spec keeps --na. Both skills show the form.

<!-- fr:journal kind=finding scope=debug id=fix-2207 created=2026-12-24T21:19:57+00:00 state=fixed -->
### fix-2207 · finding [fixed] · Children of one omp task call are read from its progress entries

OmpFile.dispatches; the wording for one child is still read when there is no progress. Test: test_children_started_together_by_one_task_call_are_all_observed.

<!-- fr:journal kind=finding scope=debug id=fix-2223 created=2026-12-24T21:19:57+00:00 state=fixed -->
### fix-2223 · finding [fixed] · The record path is normalised once

fr.record.model.own_record; a link or an outside path is a one-line refusal. Tests: tests/unit/test_gate_records.py.

<!-- fr:journal kind=decision scope=debug id=lookup-by-branch-only created=2026-12-24T22:20:39+00:00 decided_by=operator -->
### lookup-by-branch-only · decision · Find a PR's feature among the features of its branch alone

Asked after three attempts at feature_of_pr each brought up a new wrong answer (d-r1/d-r2, d-r6/d-r7, d-r8/d-r9). The operator chose to drop the search for the PR's commits in features of other branches: only features that name the PR's branch are asked; one is used unless its record proves another PR; several are told apart by the merge record, else refused with their runs listed; none lets the pass stand on the PR alone, said aloud; an invalid feature.yaml that may be the branch's is refused by name.

<!-- fr:journal kind=decision scope=debug id=fix-stealth-skips-here created=2026-12-24T23:01:14+00:00 decided_by=operator -->
### fix-stealth-skips-here · decision · Fix d-r17 (landing-order skips under stealth) in this PR

The last review raised it as out of scope: it was there before this change. The operator chose to fix it here rather than file it.

<!-- fr:journal kind=finding scope=debug id=earlier-1 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-1 · finding [open] (reviewer: in scope) · feature_of_pr matches on the branch's live head, so a reused branch files a pass under the wrong feature or is refused as ambiguous

FixReview, first review.

<!-- fr:journal kind=finding scope=debug id=earlier-2 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-2 · finding [open] (reviewer: in scope) · gate pass under quiet always refuses when the merged feature has no branch or none exists, and --run cannot help where there is no run

FixReview, first review.

<!-- fr:journal kind=finding scope=debug id=earlier-3 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-3 · finding [open] (reviewer: in scope) · _children counts omp tasks that failed to schedule, and phantom ids quoted in text, as dispatched children

FixReview, first review.

<!-- fr:journal kind=finding scope=debug id=earlier-4 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-4 · finding [open] (reviewer: in scope) · _NONE_RE refuses real steps such as 'None (the default) is selected' as if they said there is no step

FixReview, first review.

<!-- fr:journal kind=finding scope=debug id=earlier-5 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-5 · finding [open] (reviewer: in scope) · plan self-review and deliver refuse a merged, frozen spec's None Test Plan although docs and docstring say merged specs are not asked

FixReview, first review.

<!-- fr:journal kind=finding scope=debug id=earlier-6 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-6 · finding [open] (reviewer: in scope) · feature_of_pr files a pass under an unrelated feature whose close-out or conversion record names the PR's merge commit

FixReviewTwo, second review. Reproduced on PR 1139 and PR 487 of this repo.

<!-- fr:journal kind=finding scope=debug id=earlier-7 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-7 · finding [open] (reviewer: in scope) · a branch's only feature is refused as another merge when its record is a conversion or close-out commit

FixReviewTwo, second review. 10 of the 15 PRs that still held a gate.

<!-- fr:journal kind=finding scope=debug id=earlier-8 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-8 · finding [open] (reviewer: in scope) · feature_of_pr takes a feature's recorded base as proof, so another PR's gate pass is filed under a feature cut from its merge

FixReviewThree, third review.

<!-- fr:journal kind=finding scope=debug id=earlier-9 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-9 · finding [open] (reviewer: in scope) · feature_of_pr says no feature's when the PR's own feature.yaml is invalid but names the branch

FixReviewThree, third review.

<!-- fr:journal kind=finding scope=debug id=earlier-10 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-10 · finding [open] (reviewer: in scope) · feature_of_pr misses an invalid feature.yaml of the branch beside a valid feature with no merge record

FixReviewFour, fourth review.

<!-- fr:journal kind=finding scope=debug id=earlier-11 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-11 · finding [open] (reviewer: in scope) · a converted or late record (head equal to merge) still counts as a positive match

FixReviewFour, fourth review.

<!-- fr:journal kind=finding scope=debug id=earlier-12 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-12 · finding [open] (reviewer: in scope) · feature_of_pr ignores a feature's fork

FixReviewFour, fourth review.

<!-- fr:journal kind=finding scope=debug id=earlier-13 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-13 · finding [open] (reviewer: in scope) · fr gate pass ignores the placement fetch_switch returns, so a stale clone of a repo that left quiet dies with a traceback

FixReviewFive, fifth review.

<!-- fr:journal kind=finding scope=debug id=earlier-14 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-14 · finding [open] (reviewer: in scope) · an inserted sentence in 01-fr-goal.md makes the page say that a misfiled records directory is pending

FixReviewSix, sixth review.

<!-- fr:journal kind=finding scope=debug id=earlier-15 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-15 · finding [open] (reviewer: in scope) · feature_of_pr reads the local fr worktree, so when it has diverged from origin/fr a gate pass is lost or filed in the wrong feature

FixReviewEight.

<!-- fr:journal kind=finding scope=debug id=earlier-16 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-16 · finding [open] (reviewer: in scope) · when no candidate feature has a run, the refusal asks for a --run that cannot exist

FixReviewEight.

<!-- fr:journal kind=finding scope=debug id=earlier-17 created=2026-12-24T23:23:57+00:00 state=open review_scope=out -->
### earlier-17 · finding [open] (reviewer: out of scope) · under stealth _gate_passes resolves the tracking clone as the repo layout, so landing-order skips cannot be read or recorded

FixReviewEight. There before this change.

<!-- fr:journal kind=finding scope=debug id=earlier-18 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-18 · finding [open] (reviewer: in scope) · fr gate pass without --yes replays the shared local fr branch

FixReviewNine.

<!-- fr:journal kind=finding scope=debug id=earlier-20 created=2026-12-24T23:23:57+00:00 state=open review_scope=in -->
### earlier-20 · finding [open] (reviewer: in scope) · the fr gate pass preview reads only the pushed branch, so with unpushed fr commits it contradicts --yes

FixReviewTen, which skipped the number d-r19.

<!-- fr:journal kind=review scope=debug id=review-fix created=2026-12-24T23:23:57+00:00 -->
### review-fix · review · Independent review of the fix and its declaration: none left, after ten rounds that raised nineteen findings

FixReviewEleven read origin/main...5b42a9339e and the follow-up declaration (none) and raised nothing. Ten earlier reviewers, whose attempts were abandoned as each fix changed the code, raised d-r1 to d-r18 and d-r20. They are recorded here as earlier-<k> with the reviewer's tag, because fr takes a d-r<k> only from the reviewer of the open attempt. All are fixed, each code finding with a test.

<!-- fr:journal kind=finding scope=debug id=earlier-1-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-1 -->
### earlier-1-resolved · finding [fixed] · resolves earlier-1: feature_of_pr matches on the branch's live head, so a reused branch files a pass under the wrong feature or is refused as ambiguous

What the branch points at is no evidence. test_the_live_head_of_a_branch_used_again_is_no_evidence.

<!-- fr:journal kind=finding scope=debug id=earlier-2-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-2 -->
### earlier-2-resolved · finding [fixed] · resolves earlier-2: gate pass under quiet always refuses when the merged feature has no branch or none exists, and --run cannot help where there is no run

A PR that is no feature's passes, and fr says that nothing was recorded. test_a_pr_that_is_no_features_passes_with_nothing_recorded, test_a_feature_pushed_from_elsewhere_is_fetched_first.

<!-- fr:journal kind=finding scope=debug id=earlier-3-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-3 -->
### earlier-3-resolved · finding [fixed] · resolves earlier-3: _children counts omp tasks that failed to schedule, and phantom ids quoted in text, as dispatched children

Failed entries are skipped, and the text is read only without progress entries. test_a_task_omp_could_not_schedule_is_no_child.

<!-- fr:journal kind=finding scope=debug id=earlier-4-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-4 -->
### earlier-4-resolved · finding [fixed] · resolves earlier-4: _NONE_RE refuses real steps such as 'None (the default) is selected' as if they said there is no step

A list item reads as None only for the word alone, or followed by a colon or a dash. test_a_real_step_is_never_read_as_none.

<!-- fr:journal kind=finding scope=debug id=earlier-5-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-5 -->
### earlier-5-resolved · finding [fixed] · resolves earlier-5: plan self-review and deliver refuse a merged, frozen spec's None Test Plan although docs and docstring say merged specs are not asked

A spec that merged is not asked. test_a_merged_spec_is_not_asked_again, test_under_repo_a_spec_the_default_branch_holds_is_not_asked_again.

<!-- fr:journal kind=finding scope=debug id=earlier-6-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-6 -->
### earlier-6-resolved · finding [fixed] · resolves earlier-6: feature_of_pr files a pass under an unrelated feature whose close-out or conversion record names the PR's merge commit

Only features of the PR's branch are asked (decision lookup-by-branch-only). test_a_record_a_conversion_wrote_claims_no_other_pull_request; a replay over 1002 merged PRs resolves none to another branch's feature.

<!-- fr:journal kind=finding scope=debug id=earlier-7-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-7 -->
### earlier-7-resolved · finding [fixed] · resolves earlier-7: a branch's only feature is refused as another merge when its record is a conversion or close-out commit

A record whose head is its merge says nothing against the PR, and a refusal lists the runs for --run. The same test and replay.

<!-- fr:journal kind=finding scope=debug id=earlier-8-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-8 -->
### earlier-8-resolved · finding [fixed] · resolves earlier-8: feature_of_pr takes a feature's recorded base as proof, so another PR's gate pass is filed under a feature cut from its merge

Recorded heads and the base are no evidence. test_a_feature_cut_from_the_merge_does_not_claim_it.

<!-- fr:journal kind=finding scope=debug id=earlier-9-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-9 -->
### earlier-9-resolved · finding [fixed] · resolves earlier-9: feature_of_pr says no feature's when the PR's own feature.yaml is invalid but names the branch

Refused, naming the file. test_an_invalid_feature_file_of_the_branch_is_refused_by_name.

<!-- fr:journal kind=finding scope=debug id=earlier-10-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-10 -->
### earlier-10-resolved · finding [fixed] · resolves earlier-10: feature_of_pr misses an invalid feature.yaml of the branch beside a valid feature with no merge record

CleanLayout.refuse_doubtful is asked whatever valid features the branch has. test_an_invalid_file_is_refused_beside_a_valid_one_of_the_branch.

<!-- fr:journal kind=finding scope=debug id=earlier-11-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-11 -->
### earlier-11-resolved · finding [fixed] · resolves earlier-11: a converted or late record (head equal to merge) still counts as a positive match

Such a record is neither a match nor a counterproof. test_a_converted_record_of_a_branch_used_again_is_no_match.

<!-- fr:journal kind=finding scope=debug id=earlier-12-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-12 -->
### earlier-12-resolved · finding [fixed] · resolves earlier-12: feature_of_pr ignores a feature's fork

Branch and fork are compared together. test_a_branch_of_a_fork_is_not_this_repos_branch_of_that_name.

<!-- fr:journal kind=finding scope=debug id=earlier-13-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-13 -->
### earlier-13-resolved · finding [fixed] · resolves earlier-13: fr gate pass ignores the placement fetch_switch returns, so a stale clone of a repo that left quiet dies with a traceback

The placement the fetch found decides. test_a_repo_that_left_quiet_since_the_last_fetch_records_nothing.

<!-- fr:journal kind=finding scope=debug id=earlier-14-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-14 -->
### earlier-14-resolved · finding [fixed] · resolves earlier-14: an inserted sentence in 01-fr-goal.md makes the page say that a misfiled records directory is pending

The sentence moved to the end of the paragraph.

<!-- fr:journal kind=finding scope=debug id=earlier-15-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-15 -->
### earlier-15-resolved · finding [fixed] · resolves earlier-15: feature_of_pr reads the local fr worktree, so when it has diverged from origin/fr a gate pass is lost or filed in the wrong feature

claim.take_up puts this clone's commits on top of the pushed ones first, or refuses. test_what_others_pushed_counts_beside_unpushed_commits_here.

<!-- fr:journal kind=finding scope=debug id=earlier-16-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-16 -->
### earlier-16-resolved · finding [fixed] · resolves earlier-16: when no candidate feature has a run, the refusal asks for a --run that cannot exist

Then the pass stands on the PR alone, said aloud. test_with_no_run_to_name_the_pass_stands_on_the_pr_alone.

<!-- fr:journal kind=finding scope=debug id=earlier-17-resolved created=2026-12-24T23:23:57+00:00 state=open resolves=earlier-17 out_of_scope=true -->
### earlier-17-resolved · finding [out-of-scope] · resolves earlier-17: under stealth _gate_passes resolves the tracking clone as the repo layout, so landing-order skips cannot be read or recorded

There before this change. The operator chose to fix it in this PR (decision fix-stealth-skips-here); the fix and its test, test_an_order_skip_is_found_under_stealth, are in the reviewed head. fr takes the operator's word for it only after this record exists, so the fixed state follows in a record of its own.

<!-- fr:journal kind=finding scope=debug id=earlier-18-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-18 -->
### earlier-18-resolved · finding [fixed] · resolves earlier-18: fr gate pass without --yes replays the shared local fr branch

Only --yes takes the pushed commits up. test_a_preview_moves_no_commit_of_this_checkout.

<!-- fr:journal kind=finding scope=debug id=earlier-20-resolved created=2026-12-24T23:23:57+00:00 state=fixed resolves=earlier-20 -->
### earlier-20-resolved · finding [fixed] · resolves earlier-20: the fr gate pass preview reads only the pushed branch, so with unpushed fr commits it contradicts --yes

A preview reads the pushed branch only where the checkout lacks something of it, and says so. test_a_preview_counts_the_commits_that_only_this_clone_has.

<!-- fr:journal kind=finding scope=debug id=earlier-17-resolved-2 created=2026-12-24T23:37:51+00:00 state=fixed resolves=earlier-17 answered_by=operator -->
### earlier-17-resolved-2 · finding [fixed] · resolves earlier-17: under stealth _gate_passes resolves the tracking clone as the repo layout, so landing-order skips cannot be read or recorded

The checkout's own layout is asked: test_an_order_skip_is_found_under_stealth. The operator chose to keep the fix in this PR.

<!-- fr:journal kind=discovery scope=debug id=fragment-on-fr created=2026-12-24T23:45:23+00:00 -->
### fragment-on-fr · discovery · CI refused the change fragment on the product branch

Under quiet it lives on the fr branch: fr change add wrote it there, and .changes/fix-batch-gate-records.yaml is removed. origin/main (v11.5.1) is merged in, with no conflict. That is all that changed since the last review.

<!-- fr:journal kind=review scope=debug id=review-final created=2026-12-25T00:06:21+00:00 -->
### review-final · review · Independent review of the final head and its declaration: nothing raised

FixReviewTwelve read origin/main...b05f616ec5, recomputed the merge of v11.5.1 and found it unedited, and read the follow-up declaration (none), which it found right. No findings.

<!-- fr:journal kind=discovery scope=debug id=main-at-11-5-2 created=2026-12-25T01:07:40+00:00 -->
### main-at-11-5-2 · discovery · origin/main (v11.5.2) merged in for the CI proof

deliver needs a CI run on a merge with the current main, and the forge names that base only for a head that holds it. No conflict; nothing else changed since the last review.

<!-- fr:journal kind=review scope=debug id=review-at-11-5-2 created=2026-12-25T01:09:36+00:00 -->
### review-at-11-5-2 · review · Independent review of the head with v11.5.2 merged in: nothing raised

FixReviewThirteen recomputed the merge and found it unedited, checked what v11.5.2 brought against this branch, read the whole diff and the follow-up declaration (none). No findings.

<!-- fr:journal kind=discovery scope=debug id=main-at-11-5-3 created=2026-12-25T01:25:31+00:00 -->
### main-at-11-5-3 · discovery · origin/main (v11.5.3) merged in for the CI proof

main moved again while CI ran. No conflict; nothing else changed since the last review.

<!-- fr:journal kind=review scope=debug id=review-at-11-5-3 created=2026-12-25T01:27:48+00:00 -->
### review-at-11-5-3 · review · Independent review of the head with v11.5.3 merged in: nothing raised

FixReviewFourteen recomputed the merge and found it unedited, checked what v11.5.3 brought against this branch, read the whole diff and the follow-up declaration (none). No findings.

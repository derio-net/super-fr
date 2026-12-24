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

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

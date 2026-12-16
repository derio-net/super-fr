<!-- fr:journal-schema=5 -->
# Journal: 2026-12-07-gates-and-queue

<!-- fr:journal kind=finding scope=plan id=48b5810e4454 created=2026-12-16T11:27:05+00:00 phase=1 state=fixed review_scope=in -->
### 48b5810e4454 · finding [fixed] (reviewer: in scope) · after the rename, readers that compared a gate against the literal devops never matched and failed open (phase 1)

ops/holds.py, ops/gap.py, ops/testplan.py, ops/gate.py (instance_of), gatebackfill/trackers.py and candidates.py, triage/pr_gates.py, plan_review/checks.py, closeout.py, triage/batch_closeout.py and ops/placement.py compared against the string devops, so with the new vocabulary an open post-merge op held nothing. Each now compares against fr.gates.POST_MERGE_OPS_GATE (ops-post) after read_old_gate. Red first: tests/unit/test_ops_gate_pass.py::test_an_open_post_merge_op_holds_ops_post_under_either_name (fr gate pass --gate ops-post, gate:devops and --gate devops all refused while a post-merge op is open). The tripwire tests/unit/test_gate_vocabulary.py::test_no_source_names_the_old_gate_outside_its_one_reader fails any such literal left in packages/fr/src (case-sensitive, docstrings excluded; lane and role names allowed by rule), and test_the_tripwire_finds_a_planted_literal proves it fires.

<!-- fr:journal kind=finding scope=plan id=a32ab5c671bc created=2026-12-16T11:27:05+00:00 phase=1 state=fixed review_scope=in -->
### a32ab5c671bc · finding [fixed] (reviewer: in scope) · labels.py tested the old name before lowercasing it, so gate:DevOps added no ops-pre hold (phase 1)

_gate_instances compared the raw label text against OLD_GATE_NAMES, and GitHub compares labels without case, so gate:DevOps and gate:DEVOPS on an open PR held no merge. It now lowercases first. Red first: tests/unit/test_gate_vocabulary.py::TestOldLabels::test_an_old_hold_in_any_case_holds_the_merge (gate:DevOps and gate:DEVOPS give pre_merge_held == {ops-pre}).

<!-- fr:journal kind=finding scope=plan id=dabfbda8fd6d created=2026-12-16T11:27:05+00:00 phase=1 state=fixed review_scope=in -->
### dabfbda8fd6d · finding [fixed] (reviewer: in scope) · a run whose plan has only pre-merge ops lost them from its Definition of Done, so a finished DevOps stage said complete over an open op (phase 1)

Once a pre-merge op promotes ops-pre rather than ops-post, run/dod.py (which walks post-merge instances only) listed none of the run's pre-merge ops. It now adds a gate:ops-pre group of every pre-merge op no other group lists (fr.ops.holds.pre_merge_op_items). Red first: tests/unit/test_ops_devops_brief.py::test_r19_a_finished_stage_with_owed_items_names_them_and_never_says_complete printed 'DevOps stage complete'.

<!-- fr:journal kind=discovery scope=plan id=fc8e25f7a9b3 created=2026-12-16T11:27:05+00:00 phase=1 -->
### fc8e25f7a9b3 · discovery · an old gate:devops on an open PR holds as ops-pre unless the caller says the plan has no pre-merge op (phase 1)

R29b says the old label is ops-pre exactly when the plan has a pre-merge op or cannot be read. No label reader (the board, readiness, the queue, the lanes) reads the plan, so labels.pre_merge_held takes old_pre=True by default: fail closed. Only release status passes old_pre=False, where the PR is merged and the label is exact. The old label is ops-post held everywhere, and an old held label and a new ops-post-passed cancel.

<!-- fr:journal kind=discovery scope=plan id=448e17e1ff66 created=2026-12-16T11:27:05+00:00 phase=1 -->
### 448e17e1ff66 · discovery · the unscoped ops-post instance still lists env-less pre-merge ops in gate_items (phase 1)

gate_items for ops-post keeps every op of its env, either phase, so fr gate pass --gate ops-post (and an old devops pass) never passes over an open pre-merge op. The DoD's ops-pre group lists only the pre-merge ops no other group lists, so nothing is counted twice. Which unit owns which op is phase 3's (the pre-merge and post-merge units).

<!-- fr:journal kind=discovery scope=plan id=036bec4d593c created=2026-12-16T11:27:05+00:00 phase=1 -->
### 036bec4d593c · discovery · Exit.is_gated stays R6's post-merge question: a run with ops-pre alone is not gated (phase 1)

is_gated is true iff a post-merge gate is in the run's gates; ops-pre is not one. Its callers are fr verification exit's output and the driver's close-out hold, both post-merge questions, so a pre-merge-only run closes out once merged. tests/unit/test_ops_exit_promotion.py pins it.

<!-- fr:journal kind=discovery scope=plan id=df6276850d7f created=2026-12-16T11:27:05+00:00 phase=1 -->
### df6276850d7f · discovery · no judgements field carries a gate name; the old name reaches triage only through facts, labels and ExitBlock (phase 1)

The R29b carrier table covers the facts file's config.exit.gates (ExitBlock's before validator) and the labels collect reads (GATE_LABELS lists the old name too, so collect still finds gate:devops PRs). judgements.yaml holds no gate field, so nothing there needs reading.

<!-- fr:journal kind=discovery scope=plan id=79af7e3a57c3 created=2026-12-16T11:27:05+00:00 phase=1 -->
### 79af7e3a57c3 · discovery · the held modules stayed within budget: run_cmd.py and batch_drive.py line-neutral, triage_batch_cmd.py untouched (phase 1)

awaiting_devops became awaiting_ops_pre in batch_drive.py on the same line, and run_cmd.py's one wording change kept its line count. An environment name is now at most 29 characters (ENV_MAX), so gate:ops-post@<env>-passed fits 50.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-16T11:27:05+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the split is a vocabulary change in fr.gates plus one phase test in plan_op_promotion and _promote; each reads as the spec states it, with nothing duplicated to extract

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-16T11:27:05+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the one cleanup the task needed was made during it: gate_items' op loop moved into ops/holds.py's _op_items, which the new pre_merge_op_items shares; every reader now calls read_old_gate, so nothing is left to fold

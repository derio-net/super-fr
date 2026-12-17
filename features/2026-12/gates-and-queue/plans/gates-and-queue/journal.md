<!-- fr:journal-schema=6 -->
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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-16T12:28:37+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · gate-ledger figures, AGENTS.md and the ops/holds.py docstring still wrote gate:devops (phase 1)

The redrawn figure is embedded in fr-exit-gates.md and index.md beside text saying fr no longer writes the old name.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-16T12:28:37+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · the triage exit: remap (ExitBlock) accepted ops-pre (phase 1)

R29b: ops-pre is never written by hand as a gate line; a remap to it held every run of a kind before merge with no pre-merge op.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-16T12:28:37+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · an old gate:devops-passed (any case) also passed ops-pre (phase 1)

R29b maps it to the matching ops-post instance only; R29c makes ops-pre-passed count only with a marker and a write-access actor.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-16T12:28:37+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · no reader told pre_merge_held that an open PR's plan has no pre-merge op (phase 1)

lanes, readiness and the queue barrier held an in-flight gate:devops PR with only post-merge ops before merge, against R29a/R29b.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-16T12:28:37+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · the 29-character environment limit was applied on read (phase 1)

Old gate:devops@<30-31 chars> labels and their -passed became permanent malformed holds that could not be passed again; frozen merged environments: lines stopped reading.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-16T12:28:37+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · the old-name tripwire was case-sensitive, allowed a bare devops in two role modules and scanned only the fr package (phase 1)

A comparison spelled DevOps, or a gate comparison in triage/model.py or waits.py, or one in another package, passed it.

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-16T12:28:37+00:00 phase=1 lens=errors step=review-phase -->
### lens-errors-1 · lens · several readers choose between failing open and closed on old data (old_pre, old-length environments, old pass labels) (phase 1)

<!-- fr:journal kind=lens scope=plan id=lens-docs-accuracy-1 created=2026-12-16T12:28:37+00:00 phase=1 lens=docs-accuracy step=review-phase -->
### lens-docs-accuracy-1 · lens · the gate rename touches ~25 pages and two figures; one figure was missed in phase 1 (phase 1)

<!-- fr:journal kind=review scope=plan id=p1-review-1 created=2026-12-16T12:28:37+00:00 phase=1 -->
### p1-review-1 · review · phase 1 reviewed: six findings, all in scope, all fixed with tests (phase 1)

Independent reviewer over spec R29a/R29b, plan 01.yaml and 4a2ea23e1e..8762001137: p1-r1..p1-r6 raised, all in scope. Fixed in d54a859865, 21b751126d, b646fe5a52, 306cc921cc, 0a313c5758, 0ac1932f63, f204c652d6 and 8676656fc1. The reviewer confirmed the two earlier security findings (literal devops comparisons failing open; gate:DevOps skipping the pre-merge hold) are fixed with tests. A follow-up security scan of the p1-r4 fix (first emitted plan only, unpinned plan read, unchecked plan folder name) was fixed in 8676656fc1. Dependency noted: phase 1 writes no gate:ops-pre-passed; phase 3 adds that writer and must land in the same PR.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-16T12:28:37+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: gate-ledger figures, AGENTS.md and the ops/holds.py docstring still wrote gate:devops (phase 1)

b646fe5a52 redraws both figures and fixes AGENTS.md and holds.py; tests/unit/test_gate_vocabulary.py::test_no_site_figure_draws_the_old_gate.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-16T12:28:37+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: the triage exit: remap (ExitBlock) accepted ops-pre (phase 1)

21b751126d refuses ops-pre in ExitBlock with spec_section's message (fr.gates.PRE_MERGE_NOT_WRITTEN); test_gate_vocabulary.py::test_ops_pre_in_a_triage_exit_remap_is_refused_naming_the_op_phase.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-16T12:28:37+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: an old gate:devops-passed (any case) also passed ops-pre (phase 1)

d54a859865: an old -passed label passes the matching ops-post alone; test_gate_vocabulary.py::TestOldLabels::test_an_old_passed_label_never_passes_ops_pre and ::test_old_passed_labels_pass_the_matching_ops_post_instance.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-16T12:28:37+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: no reader told pre_merge_held that an open PR's plan has no pre-merge op (phase 1)

0ac1932f63 carries the plan's verdict as CursorPosition.pre_ops (default True, facts schema 24) to lanes, readiness and the queue barrier; 8676656fc1 reads every emitted plan the run owns at one pinned commit and holds on any error or odd name. tests/unit/test_gate_split.py (board, readiness/barrier, every-plan, not-own-plan, hostile names, error holds, pinned commit) and test_triage_ledger_quiet.py.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-16T12:28:37+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: the 29-character environment limit was applied on read (phase 1)

0a313c5758 reads up to 31 characters and writes at most 29; f204c652d6 docs. test_gate_split.py::test_a_31_character_environment_still_reads_on_a_spec_line_and_an_op, ::test_a_30_character_environment_is_refused_where_it_is_written, ::test_an_old_long_environment_label_reads_and_passes_in_its_own_spelling, ::test_a_new_label_of_a_30_character_environment_is_never_written.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-16T12:28:37+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: the old-name tripwire was case-sensitive, allowed a bare devops in two role modules and scanned only the fr package (phase 1)

306cc921cc: case-insensitive, every packages/*/src, the role only as the Role literal or a lanes tuple; planted-literal tests in test_gate_vocabulary.py for each gap; two real literals now derive from Role.

<!-- fr:journal kind=discovery scope=plan id=4c416f086266 created=2026-12-16T13:01:01+00:00 phase=2 -->
### 4c416f086266 · discovery · fr migrate artifacts --yes touched three files of this feature and committed none of them (phase 2)

It migrated features/2026-12/gates-and-queue/spec.md (fr_schema 3 -> 4; gate: queue-continuous-live=devops -> ops-post), spec-journal.md and plans/gates-and-queue/journal.md (journal-schema 5 -> 6, stamp only: neither carries a gate= token or an exit baseline yet). It left them uncommitted in the shared fr worktree, so they were committed by name in f0360b3c29. It also said the epic root was not migrated because the fr branch holds other sessions' unpushed commits; the epic journals carry no gate name, so the hop there is stamp only and the next fr run on a pushed tip does it. Every other feature's stale spec and journal is listed as another feature's and left for its own fr (a merged root stays frozen and is rewritten in memory by migrate_text). The op install-release follows the merge, so a session on the released fr reads these new stamps as current.

<!-- fr:journal kind=decision scope=plan id=6bb8f24e8100 created=2026-12-16T13:01:01+00:00 phase=2 -->
### 6bb8f24e8100 · decision · the spec hop's refusal of a long environment also runs in memory, so a merged spec with one would be a per-file read failure (phase 2)

R29a says the migration refuses a live artifact with an environment name over 29 characters. The hop raises in fn, and migrate_text runs the same fn over a merged root, so a merged spec with a 30- or 31-character environment would fail to read across features (a per-file problem the view names, not a crash). No spec on the fr branch has one (the only environments: lines are staging, prod and one inside a fence), so the refusal stays a single code path rather than a flag that skips it in memory.

<!-- fr:journal kind=decision scope=plan id=d8669731b756 created=2026-12-16T13:01:01+00:00 phase=2 -->
### d8669731b756 · decision · a write that raises a journal's stamp rewrites its old gate names in the same write (phase 2)

appended_journal_text raises a lower stamp to the current one when it appends an owed, op, lens or epic entry, without migrating (an archived journal is never migrated). At journal 6 that would certify a body that still says gate=devops, which the validator now refuses, so _at_current_stamp runs fr.artifacts.gate_names.rewrite_journal first. Pinned by tests/unit/test_migration_gate_names.py::test_a_write_that_raises_a_journal_stamp_rewrites_its_old_names.

<!-- fr:journal kind=discovery scope=plan id=721bc859f093 created=2026-12-16T13:01:01+00:00 phase=2 -->
### 721bc859f093 · discovery · fr-devops-gate's SKILL.md was 121 lines after phase 1, over the 120-line skill limit (phase 2)

tests/unit/test_skill_validation.py::TestSkillValidation::test_under_120_lines[fr-devops-gate] failed on the branch before this phase; the two-gate paragraph was reflowed to three lines (now 120) while it gained the migrate sentence. The agents name no gate, so the agents kind needed no hop.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-16T13:01:01+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the three rewrites share one match-and-replace helper (_new/_replace) and one heading reader in gate_names.py, written that way in green; the skill and doc passes were the step's own refactor, and no other module grew

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-16T13:15:46+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · the spec hop's over-29 environment refusal also fired in migrate_text, so a merged frozen spec with a 30-31 char environment became unreadable (phase 2)

Reproduced: migrate_text('spec', stamp-3 spec with a 31-char environment) raised ValueError; fr validate artifacts --allow-migratable would stay red for a root that can never change.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-16T13:15:46+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · the migration's grammar differed from the readers (a # line ended Verification, [devops]Apply rewritten, indented environments unchecked) (phase 2)

spec_section._section_span ends only at ##, fr.spec._TAG_RE needs whitespace and text after ], _envs strips the line.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-16T13:15:46+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · a decision carrying gate= did not raise the journal stamp (phase 2)

_STAMPING_KINDS was {owed, op, lens}; gate=ops-post could land in a stamp-5 journal that a released fr reads as having no owner gate.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-16T13:15:46+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · the _gate_names_rewritten docstring said past 6 and claimed a byte-preserving rewrite (phase 2)

devops -> ops-post changes length; offsets were safe only because the stamp is the first line.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-16T13:15:46+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · plan step P2.T1.S2's note naming the migrated files was missing (phase 2)

02.yaml had note null for every step.

<!-- fr:journal kind=review scope=plan id=p2-review-1 created=2026-12-16T13:15:46+00:00 phase=2 -->
### p2-review-1 · review · phase 2 reviewed: five findings, all in scope, all fixed (phase 2)

Independent reviewer over spec R57/R29b, plan 02.yaml and 8676656fc1..012beabae4 plus fr commit f0360b3c29. Fixed in abab663f3b and 576dbc7e48 (code) and fr commit 8035378ab0 (plan note). Stamp bumps, registered hops, validators, hop-by-hop chain tests, the in-memory rule and the four mirror syncs were checked and pass. The reviewer suggested a compat lens; this repo has none, and the concern (old-name reader vs new stamps across released fr, merged and live roots) is carried by the errors lens already in the set.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-16T13:15:46+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: the spec hop's over-29 environment refusal also fired in migrate_text, so a merged frozen spec with a 30-31 char environment became unreadable (phase 2)

576dbc7e48: runner.migrate_text sets runner.IN_MEMORY; _migrate_spec refuses a long environment only on disk. tests/unit/test_migration_gate_names.py::test_a_merged_spec_with_a_long_environment_still_reads_in_memory; the on-disk refusal stays in ::test_a_spec_with_a_long_environment_is_refused_by_name_and_the_rest_migrate.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-16T13:15:46+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: the migration's grammar differed from the readers (a # line ended Verification, [devops]Apply rewritten, indented environments unchecked) (phase 2)

576dbc7e48 drops the parallel grammar for spec_section._section_span/_GATE_LINE and fr.spec.test_plan_steps/_TAG_RE. test_migration_gate_names.py::test_a_level_one_heading_does_not_end_the_verification_section, ::test_a_tag_the_readers_take_as_prose_is_left_as_prose, ::test_an_indented_environments_line_is_checked_as_the_reader_reads_it.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-16T13:15:46+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: a decision carrying gate= did not raise the journal stamp (phase 2)

abab663f3b: any entry carrying gate= raises the journal to stamp 6. test_migration_gate_names.py::test_a_decision_with_an_owner_gate_raises_the_journal_stamp.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-16T13:15:46+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: the _gate_names_rewritten docstring said past 6 and claimed a byte-preserving rewrite (phase 2)

abab663f3b rewrites the old names after the stamp is written, so no earlier offset is reused, and corrects the docstring; covered by test_a_write_that_raises_a_journal_stamp_rewrites_its_old_names.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-16T13:15:46+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: plan step P2.T1.S2's note naming the migrated files was missing (phase 2)

fr commit 8035378ab0: P2.T1.S2's note names spec.md, spec-journal.md and plans/gates-and-queue/journal.md (migrated in f0360b3c29).

<!-- fr:journal kind=decision scope=plan id=f0aef6e36696 created=2026-12-16T14:49:27+00:00 phase=3 -->
### f0aef6e36696 · decision · the fold names the features it left out unread (Effective.dropped) instead of the ops-gap check parsing notices (phase 3)

R29h: read_ledgers and _merged_outside append the dropped key; _refuse_an_ops_gap refuses on any (d-2043-any-dropped-feature). A notice is prose; a field cannot be misread.

<!-- fr:journal kind=decision scope=plan id=dce8dda49bb3 created=2026-12-16T14:49:27+00:00 phase=3 -->
### dce8dda49bb3 · decision · meets_dependency(stage, labels=()) keeps one-argument callers as before; a merged PR's unread labels are told by gated_prs, unknown when that read failed (phase 3)

R29e. A finished batch's merged PR carries no labels in facts; collect's gated_prs lists the merged PRs still holding a gate, so absence there with no gated_unread for the repo means none held.

<!-- fr:journal kind=decision scope=plan id=4857abb26943 created=2026-12-16T14:49:27+00:00 phase=3 -->
### 4857abb26943 · decision · gate:ops-pre-passed admits only through the driver's settlement (qs.released), never as a bare label (phase 3)

R29c: readiness.gated reads the hold with the pass label filtered out; the board, which reads no settlement, shows such a PR as not ready (test_p3_r9_a_pass_label_alone_is_not_ready_on_the_board).

<!-- fr:journal kind=decision scope=plan id=61352b432fd3 created=2026-12-16T14:49:27+00:00 phase=3 -->
### 61352b432fd3 · decision · the profiles kind is not bumped for gates:; the gate-pass kind is (1 -> 2) (phase 3)

A profile entry is read as a free mapping by every released fr (no closed-world model; validate_profiles checks top-level keys only), so an old reader ignores gates: and raises nothing, and an old fr ignoring it serves every gate, today's meaning; a bump would also force a migration of the configuration branch's .fr/profiles.yaml. The gate-pass file is closed-world, so skips: moved it to 2 with the stamp-only hop fr.artifacts.gate_pass_skips.

<!-- fr:journal kind=decision scope=plan id=39276a3b8060 created=2026-12-16T14:49:27+00:00 phase=3 -->
### 39276a3b8060 · decision · the landing order trusts ops-post -passed labels as the ledger and never reads an ops-pre label (phase 3)

Security review (b): fr.ops.order lists ops-post instances alone (test_the_order_never_counts_an_ops_pre_label_pass_or_hold); the ops-pre pass is verified by merged_head with its marker and a write-access adder. ops-post and tester -passed labels keep the existing ledger trust model.

<!-- fr:journal kind=finding scope=plan id=58672890eea1 created=2026-12-16T14:49:27+00:00 phase=3 state=fixed review_scope=in -->
### 58672890eea1 · finding [fixed] (reviewer: in scope) · merged_head waived the verified-head check on label state alone (security review) (phase 3)

Fixed: this host's recorded stage-1 head binds the merge (or a clean succession) whatever the labels say; a plan with a pre-merge op counts as held without the label and needs the settled pass. Stage 2 now writes the pass also where no queue serves the repo. Tests: test_stage_3_holds_the_merged_head_to_this_hosts_stage_1_whatever_the_labels, test_a_plan_with_a_pre_merge_op_and_no_ops_pre_label_counts_as_held.

<!-- fr:journal kind=finding scope=plan id=810c331d96f9 created=2026-12-16T14:49:27+00:00 phase=3 state=fixed review_scope=in -->
### 810c331d96f9 · finding [fixed] (reviewer: in scope) · a landing-order listing that reached its limit read as a clear order (security review) (phase 3)

Fixed: earlier_open raises OrderReadError naming MERGED_LIMIT when a listing reaches it, and the unit refuses with code 2. Test: test_a_listing_at_its_limit_refuses_naming_the_limit.

<!-- fr:journal kind=finding scope=plan id=94e8da04ce0a created=2026-12-16T14:49:27+00:00 phase=3 state=open review_scope=in -->
### 94e8da04ce0a · finding [open] (reviewer: in scope) · scenario ops-gate-split drives the queue and the order through the candidate's engine, not a two-clone CLI walk against a fake forge (phase 3)

P3.T4.S3 asked for the post-merge unit run from a second clone with no host state, the landing-order refusal and its recorded skip, on the installed candidate's CLI. The scenario covers the CLI flags (--gate, --before needs --why), the queue hold and the landing with no barrier, earlier_open and the skip record through the candidate's Python; the second-clone and refusal paths are unit-tested with the gate fakes (test_the_post_unit_starts_on_a_host_with_no_state, test_the_post_unit_waits_for_an_earlier_prs_open_ops_and_names_it). Closing it means porting fr-ops-gate-stage.sh's fake-forge driver into the scenario.

<!-- fr:journal kind=discovery scope=plan id=4f671cc283e2 created=2026-12-16T14:49:27+00:00 phase=3 -->
### 4f671cc283e2 · discovery · #2054 (the fr-queue/** push run folding the landing PR's own feature) is not in phase 3's plan; the #2055 lines (driver _one_feature, triage/drift.py, fr run advance) were not touched (phase 3)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-16T14:49:27+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the split is data (PRE_UNIT, POST_UNIT) and two small runners beside run(); nothing duplicated was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-16T14:49:27+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

merged_head and the profile scoping are single new functions read by one caller each; no older code became redundant

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-16T14:49:27+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

fr.ops.order is new and pure apart from earlier_open; the skip writer reuses commit_records and push_placement

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t5 created=2026-12-16T14:49:27+00:00 phase=3 -->
### no-refactor-p3-t5 · discovery · no-refactor-because P3.T5 (phase 3)

the refusal reads Effective.dropped, a structural field, so no notice parsing or fallback was left to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · fr ops gate without --gate bypassed the landing order (R29d) and profile gates: scoping (R29f) (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · the landing-order git log --max-count=5000 truncated silently (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · a truncated gated_prs read let a batch's after count as met early (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · release_status and lanes counted a bare gate:ops-pre-passed as the pass, without R29c's check (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · ambiguity raised in _pinned_matrix/fold/exit_for_spec escaped the ops-gap check; tests faked names_of only (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · appended() stamped every gate-pass write at 2 even with no skips (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · a recorded order skip was never read back, and re-running --before recorded it twice (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · a PR labelled gate:ops-pre with no pre-merge op could never be passed (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · profile gates: [ops-post] did not serve ops-post@<env> (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=finding scope=plan id=p3-r10 created=2026-12-16T16:00:10+00:00 phase=3 state=open review_scope=in -->
### p3-r10 · finding [open] (reviewer: in scope) · merged_head read has-pre-merge-op from the live feature root, not the pin (phase 3)

Raised by the phase 3 reviewer; evidence in the review entry p3-review-1.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-16T16:00:10+00:00 phase=3 lens=security step=review-phase -->
### lens-security-1 · lens · fail-open paths around the new trust rules: unit bypass, truncated reads, bare-label readers (p3-r1..r4) (phase 3)

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-16T16:00:10+00:00 phase=3 lens=tests step=review-phase -->
### lens-tests-1 · lens · R29h and the scenario reached the engine, not the units or the CLI walk (p3-r5, 94e8da04ce0a) (phase 3)

<!-- fr:journal kind=review scope=plan id=p3-review-1 created=2026-12-16T16:00:10+00:00 phase=3 -->
### p3-review-1 · review · phase 3 reviewed: ten findings, all in scope, all fixed; the executor's open scenario finding fixed (phase 3)

Independent reviewer over spec R29c-R29h, plan 03.yaml and 576dbc7e48..7d476023c6: p3-r1..p3-r10 raised, all in scope, fixed in 0c4eee4daf..0ac8c58b81 with a red test first each. It judged 94e8da04ce0a understated (the scenario never ran either unit through the CLI); 502ed78d07 now walks both units on two quiet clones with empty host state and a fake forge, and that walk found a fresh-clone run lookup defect fixed in 6b2eb8ae4d. Checked and fine: #2055's lines untouched, the moved rows' refs exist, gate-pass 1->2 hop in memory, the profiles kind needs no bump (ProfilesV1.profiles is dict[str, Any]), the barrier removal loses nothing p1-r4 protected. Out of scope, not raised as an id: operator queue entries are never held by gate:ops-pre; that predates phase 3 and is phase 5's gated state.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: fr ops gate without --gate bypassed the landing order (R29d) and profile gates: scoping (R29f) (phase 3)

653ac5324a: the whole-stage run reads the order before each ops-post instance's stage 4 and asks the profile before each unit. tests/unit/test_ops_gate_units.py::test_the_whole_stage_run_keeps_the_landing_order, ::test_the_whole_stage_run_runs_only_the_units_its_profile_serves.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: the landing-order git log --max-count=5000 truncated silently (phase 3)

6f30447d32: the whole log is read and a PR the log does not name refuses (OrderReadError). test_ops_gate_units.py::test_a_pr_missing_from_the_landing_log_refuses, ::test_the_command_reads_the_landing_log_to_its_end.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: a truncated gated_prs read let a batch's after count as met early (phase 3)

6afb846d5f: a gated-prs Truncation for the repo makes dependency_labels unknown. tests/unit/test_triage_batch_dependency.py::test_a_gated_read_at_its_limit_leaves_a_merged_dependency_unknown.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: release_status and lanes counted a bare gate:ops-pre-passed as the pass, without R29c's check (phase 3)

b94f84a9fa (+0ac8c58b81 docs): release status counts the pass only once verified (ClientReleaseForge via untrusted_label + marker; release.py fills opsPrePass from the adder and marker author, non-bot with write); lanes drops the pass labels. test_release_status.py::test_an_unverified_ops_pre_pass_label_holds_a_final, ::test_the_facts_forge_counts_only_a_pass_release_py_verified, ::test_the_client_forge_verifies_an_ops_pre_pass_by_its_adder_and_marker; test_release_script.py::test_an_ops_pre_pass_is_verified_by_its_adder_and_marker; test_triage_board_lanes.py::test_p3_r9_a_pass_label_alone_is_not_ready_on_the_board.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: ambiguity raised in _pinned_matrix/fold/exit_for_spec escaped the ops-gap check; tests faked names_of only (phase 3)

3c0a4ef77b: AmbiguousArtifactError is the named code-2 refusal. test_ops_gap_quiet_fold.py::test_an_ambiguous_id_anywhere_in_the_check_is_the_named_refusal (12 cases: three sources, quiet and stealth, both units).

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: appended() stamped every gate-pass write at 2 even with no skips (phase 3)

0c4eee4daf: a file stays at 1 until it holds a skip. test_ops_gate_units.py::test_a_plain_pass_stays_at_schema_1_and_only_a_skip_stamps_2, ::test_a_skip_less_pass_file_at_1_is_current_and_a_spliced_one_is_stale; test_migrate_text passes.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: a recorded order skip was never read back, and re-running --before recorded it twice (phase 3)

b1bf8d7f03: recorded skips are read from after-merge/gate-passes.yaml (unreadable refuses) and a repeat appends nothing. test_ops_gate_units.py::test_a_recorded_skip_is_read_back_and_lets_the_instance_start, ::test_a_rerun_with_before_does_not_record_the_skip_twice, ::test_recorded_skips_are_read_from_the_feature_after_merge_file.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: a PR labelled gate:ops-pre with no pre-merge op could never be passed (phase 3)

ee6cd4cacc: per R29c (no pre-merge op open holds trivially) stage 2 passes it with the operator's confirm, the marker and a write-access label, saying the pass has nothing to run; an unreadable label set refuses. Removing the label by hand was rejected: anyone with triage could then drop a real hold. test_ops_gate_units.py::test_a_held_ops_pre_with_no_pre_merge_op_is_passed_with_nothing_to_run, ::test_with_no_pre_merge_op_an_unread_label_set_refuses.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: profile gates: [ops-post] did not serve ops-post@<env> (phase 3)

741ff911ab: a gate named without an environment serves all of its environments; docs/ops.md says so. test_ops_gate_units.py::test_a_gate_without_an_environment_serves_every_environment_of_it.

<!-- fr:journal kind=finding scope=plan id=p3-r10-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=p3-r10 -->
### p3-r10-resolved · finding [fixed] · resolves p3-r10: merged_head read has-pre-merge-op from the live feature root, not the pin (phase 3)

3350872214: _has_pre_merge_op_at_pin reads the plan at the pin under quiet and stealth; a missing pin or plan refuses. test_ops_gap_quiet_fold.py::test_the_post_unit_reads_the_pre_merge_op_at_the_artifact_pin.

<!-- fr:journal kind=finding scope=plan id=94e8da04ce0a-resolved created=2026-12-16T16:00:10+00:00 phase=3 state=fixed resolves=94e8da04ce0a -->
### 94e8da04ce0a-resolved · finding [fixed] · resolves 94e8da04ce0a: scenario ops-gate-split drives the queue and the order through the candidate's engine, not a two-clone CLI walk against a fake forge (phase 3)

502ed78d07: tests/scenarios/ops-gate-split.sh walks fr ops gate --gate ops-pre and --gate ops-post on two quiet clones (empty host state, fake forge): the write-access pass check naming the read-only adder, the landing-order refusal naming PR #4, and --before/--why recording the skip in after-merge/gate-passes.yaml on origin/fr. The fresh-clone lookup it exposed is fixed in 6b2eb8ae4d. Limits: the walk's plan has no ops (a real fr ops apply under quiet needs a protected fr-config), and the driver's queue_release settlement is not CLI-driven since that would mean batch drive.

<!-- fr:journal kind=decision scope=plan id=d6140e82617b created=2026-12-16T18:56:29+00:00 phase=4 -->
### d6140e82617b · decision · a scope's queue record is started by its first event given a base (no queue_open); a pass with no scope or base lists entries and builds nothing (phase 4)

R28. fr.triage.queue_record.queue_writer appends to the scope's latest record unless an older fr drained it; with none, an event carrying base= starts one. plan_queue returns the listed-only plan for an empty scope or base rather than building on a guess (test_a_pass_with_no_scope_builds_nothing_and_never_raises).

<!-- fr:journal kind=decision scope=plan id=5e1907bd27e4 created=2026-12-16T18:56:29+00:00 phase=4 -->
### 5e1907bd27e4 · decision · batch defer, requeue and queue-retry refuse by name; the halt is lifted by fr triage queue retry; old deferred/requeued/open/drain events load and stop nothing (phase 4)

R28 removes waves from the queue, so moving a batch between waves means nothing there. The halt still exists (a refused push, a tree mismatch), so its lift moved to the queue group. Readers keep every old event kind so a judgements file an older fr wrote still loads.

<!-- fr:journal kind=decision scope=plan id=3b682c994f46 created=2026-12-16T18:56:29+00:00 phase=4 -->
### 3b682c994f46 · decision · every PR in flight occupies a dispatch slot, and dispatch still goes lowest wave first (phase 4)

Batches are still planned in waves (spec); with no wave barrier in the queue, a pr-open batch of any wave counts against max_inflight (test_every_pr_in_flight_holds_its_slot_and_dispatch_goes_lowest_wave_first).

<!-- fr:journal kind=decision scope=plan id=8313b6391259 created=2026-12-16T18:56:29+00:00 phase=4 -->
### 8313b6391259 · decision · R30 is one function, fr.triage.placement_gate.refusal; tests outside the R30 files run with it off (tests/conftest.py), placement_strict turns it on (phase 4)

Hundreds of existing batch tests build repo-placement fixtures; rewriting each to quiet would not test R30 better. The autouse fixture swaps refusal for None unless the test is marked placement_strict, which every R30 test is; the scenarios run the real candidate with no switch, so their fixtures were made quiet (_common.sh quiet_clone, fr_branch_put).

<!-- fr:journal kind=decision scope=plan id=edd2db5363e4 created=2026-12-16T18:56:29+00:00 phase=4 -->
### edd2db5363e4 · decision · an unread placement is refused as unread, never served; the board's offline snapshot (placements_read=False) judges none (phase 4)

Fail closed for the driver: a placement it could not read, or a repo missing from its snapshot, is a Need and nothing starts. The board (views.drive_snapshot) reads no clone and acts on nothing, so it judges no placement and keeps its real Needs (test_the_boards_offline_pass_judges_no_placement_and_shows_its_own_needs).

<!-- fr:journal kind=decision scope=plan id=535a4b1a8685 created=2026-12-16T18:56:29+00:00 phase=4 -->
### 535a4b1a8685 · decision · batch merge refuses a refused repo before its first pass; queue add refuses one too (phase 4)

Found in the scenarios: batch merge --yes on a repo-placement repo looped forever because the pass planned nothing it could land and never ended. It now refuses at once and writes nothing (test_batch_merge_refuses_a_repo_the_engine_does_not_serve_at_once_and_writes_nothing).

<!-- fr:journal kind=decision scope=plan id=330ed738a385 created=2026-12-16T18:56:29+00:00 phase=4 -->
### 330ed738a385 · decision · a rename to the same branch name is planned under quiet; a real rename stays refused (phase 4)

plan_rename refused every rename under quiet, which made batch adopt (it renames to the branch it already has) impossible once R30 limits the engine to quiet and stealth (test_a_rename_that_moves_nothing_is_planned_under_quiet_and_a_real_one_refused).

<!-- fr:journal kind=decision scope=plan id=b5f12b736616 created=2026-12-16T18:56:29+00:00 phase=4 -->
### b5f12b736616 · decision · release_cmd no longer reads the hold; scripts/release.py's own hold read stays, and fr placement convert no longer refuses on it (phase 4)

Per the plan, fr release status reads no fr-hold ref (test_the_forge_path_reads_no_hold_even_one_left_on_origin). scripts/release.py is not fr's code path and an absent ref reads as no hold there, so it is left for the release-script owner; the queue never writes the ref again.

<!-- fr:journal kind=decision scope=plan id=881a09bbb50c created=2026-12-16T18:56:29+00:00 phase=4 -->
### 881a09bbb50c · decision · queue_snapshot keeps its quiet/stealth filter of non-operator other entries until phase 5 removes the kinds (R29) (phase 4)

R30 means only such a repo has a queue at all, so the filter is now always on in practice; removing it with the closeout/archive/export/housekeeping kinds keeps this phase from touching R29.

<!-- fr:journal kind=finding scope=plan id=ef5d0948c529 created=2026-12-16T18:56:29+00:00 phase=4 state=open review_scope=out -->
### ef5d0948c529 · finding [open] (reviewer: out of scope) · fr acceptance check reports four rows whose level refs no longer resolve: fr-ops-deliver-section, fr-ops-devops-gate-hold, wave-queue-devops-barrier, queue-trust-label-adder-write (phase 4)

Present before phase 4 (seen on the branch before any phase-4 edit); each needs its ref re-pointed or the row amended.

<!-- fr:journal kind=finding scope=plan id=aa63cf9f34f7 created=2026-12-16T18:56:29+00:00 phase=4 state=open review_scope=in -->
### aa63cf9f34f7 · finding [open] (reviewer: in scope) · scenario wave-queue-quiet-closeout fails: a second clone's merged feature root holds a spec stamped 3 while fr writes 4 (phase 4)

Caused by an earlier phase's spec kind bump, not by the queue: the scenario's fixture writes a v3 spec on a frozen merged root. Needs the fixture written at the current stamp or the reader to migrate it in memory.

<!-- fr:journal kind=finding scope=plan id=326a7af8c86f created=2026-12-16T18:56:29+00:00 phase=4 state=open review_scope=out -->
### 326a7af8c86f · finding [open] (reviewer: out of scope) · batch adopt cannot rename a branch under quiet or stealth, and R30 now leaves it no other placement (phase 4)

plan_rename refuses a real rename under quiet (the feature's id names its branch); adopt with a different branch name now always refuses. A same-name adopt works.

<!-- fr:journal kind=finding scope=plan id=d1db4af1e115 created=2026-12-16T18:56:29+00:00 phase=4 state=open review_scope=in -->
### d1db4af1e115 · finding [open] (reviewer: in scope) · scenario fr-branch-convert-real-copy fails: the gates it compares before and after the conversion differ for the cutover and fr-branch-layout runs ({} -> ops-post) (phase 4)

Seen on the phase-4 scenario run against the live origin/fr; the compared gates come from the ops gate split (R29, phase 3), not the queue. The scenario's old-vs-new gate comparison needs to read both sides with the same gate rules.

<!-- fr:journal kind=discovery scope=plan id=837092faac36 created=2026-12-16T18:56:29+00:00 phase=4 -->
### 837092faac36 · discovery · #2054 (the fr-queue/** push run folding the landing PR's own feature) is not in phase 4's plan either; the #2055 lines (driver _one_feature, triage/drift.py, fr run advance) were not touched (phase 4)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-16T18:56:29+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

the rule is one new module (fr.triage.placement_gate) that every caller reads; batch_preflight's _placement_gate is the one adapter, so no per-verb copy was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-16T18:56:29+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the refactor was the removal itself: queue-open/drain/hold, the phase and the hold reads went from wave_queue, queue_exec, release_cmd and the driver; the record writer moved to fr.triage.queue_record, out of the held triage_batch_cmd

<!-- fr:journal kind=finding scope=plan id=ff11816e4b09 created=2026-12-16T19:32:07+00:00 phase=4 state=open review_scope=out -->
### ff11816e4b09 · finding [open] (reviewer: out of scope) · batch adopt cannot rename a branch under quiet or stealth: the quiet rename needs its own design (phase 4)

After R30 the batch engine serves only quiet and stealth, where a branch name is the feature's path below the placement's root; fr.isolation.rename.plan_rename refuses a real rename there (a same-name one goes through), so batch adopt now refuses a session on another branch before any forge call (p4-r5). Adopting such a session needs a designed rename of the feature id: the fr branch's feature directory, its feature.yaml branch, run cursors and the isolation record.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · phase 4 deleted or renamed tests cited by rows without amending them (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · rows fr-ops-deliver-section, fr-ops-devops-gate-hold, wave-queue-devops-barrier, queue-trust-label-adder-write lost their tests in phases 1-3 of this run (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · the spec 3->4 (and journal 5->6) bumps broke scenarios writing old-stamp fixtures; phase 3's R29c/R29d broke the ops gate fakes (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · fr-branch-convert-real-copy compared released vs candidate gates that R29a changes (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · batch adopt with a real rename became impossible on every placement, refused late (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · fr docs check failed: fr-isolation.md covers isolation/rename.py (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · queue retry's halted() ignored the drain rule; --yes could raise an uncaught TriageError (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · queue_trust.trust_since fell back only to queue_open events, never written now (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · fr triage queue add refused unless run from a clone of the PR's repo (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r10 · finding [open] (reviewer: in scope) · queue-trains.sh proved R30 through Python internals only (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r11 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r11 · finding [open] (reviewer: in scope) · batch replace had no R30 placement gate (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=finding scope=plan id=p4-r12 created=2026-12-16T20:29:08+00:00 phase=4 state=open review_scope=in -->
### p4-r12 · finding [open] (reviewer: in scope) · fr triage check advised a release workflow on pushes to fr-hold/** (phase 4)

Raised by the phase 4 reviewer; evidence in p4-review-1.

<!-- fr:journal kind=review scope=plan id=p4-review-1 created=2026-12-16T20:29:08+00:00 phase=4 -->
### p4-review-1 · review · phase 4 reviewed: twelve findings, all in scope, all fixed (phase 4)

Independent reviewer over spec R28/R30, plan 04.yaml and 0ac8c58b81..5a9ea4cb65. R28 and R30 code judged sound (no hold reader or writer left in packages/*/src; old events still parse; removed verbs refuse naming their replacement; every entry point refuses repo and unread placements). It re-judged the executor's four notes: ef5d0948c529 -> p4-r2 and 326a7af8c86f -> p4-r5 are this run's (in), aa63cf9f34f7 -> p4-r3, d1db4af1e115 -> p4-r4. scripts/release.py's hold read is phase 9's; the herdr-core acceptance errors are #2059's tests on main, not this run's.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: phase 4 deleted or renamed tests cited by rows without amending them (phase 4)

Rows wave-queue-operator-entry, wave-queue-visible, wave-queue-speculative-land, wave-queue-post-merge and ops-post-owed re-pointed with drop-level/add-level --feature 2026-12-gates-and-queue (fr worktree amendments); fr acceptance check --no-fetch lists no error outside the herdr rows #2059 owns.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: rows fr-ops-deliver-section, fr-ops-devops-gate-hold, wave-queue-devops-barrier, queue-trust-label-adder-write lost their tests in phases 1-3 of this run (phase 4)

Re-pointed by amendment; wave-queue-devops-barrier retired (R29g, fr commit 01d7876da1). fr acceptance check --no-fetch: no error outside the herdr rows.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: the spec 3->4 (and journal 5->6) bumps broke scenarios writing old-stamp fixtures; phase 3's R29c/R29d broke the ops gate fakes (phase 4)

01d69fad78, 3cf97b5b72, 1448a6734d, b5580c50a3: fresh fixtures stamped 4/6 (the frozen implemented/ spec keeps 3), batch replace fixtures on a quiet clone, ops gate fakes pass ops-pre and land by a named merge. Whole scenario tier: 124 passed in 1069 s.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: fr-branch-convert-real-copy compared released vs candidate gates that R29a changes (phase 4)

6215d04541: _fr_branch_says.py compares gates under one rule, leaving out the ops gates R29a re-derives; every other gate must still match. Passes in the tier.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: batch adopt with a real rename became impossible on every placement, refused late (phase 4)

9240085ec0: adopt refuses a real rename off the repo placement before any forge or runner call; da9dab842d fixes the pages. test_triage_batch_adopt.py::test_a_real_rename_off_the_repo_placement_is_refused_before_any_forge_or_runner_call. The quiet rename design itself is ff11816e4b09.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: fr docs check failed: fr-isolation.md covers isolation/rename.py (phase 4)

da9dab842d updates the page; fr docs check: 36 pages current.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: queue retry's halted() ignored the drain rule; --yes could raise an uncaught TriageError (phase 4)

9919ddc106: shares the planner's drain rule, refuses by name. ::test_a_halt_an_older_fr_drained_since_is_nothing_to_retry, ::test_a_retry_the_writer_refuses_is_a_named_refusal.

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: queue_trust.trust_since fell back only to queue_open events, never written now (phase 4)

5609e9f42c: falls back to the record's first event at its base. ::test_a_record_with_no_open_trusts_from_its_first_event_on_its_base.

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: fr triage queue add refused unless run from a clone of the PR's repo (phase 4)

75267d937f (+ c8786fdf3d identity read via Checkout.origin_repo): reads the placement at the repo's clone named by --checkout REPO=PATH. test_triage_queue_placement.py.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r10 -->
### p4-r10-resolved · finding [fixed] · resolves p4-r10: queue-trains.sh proved R30 through Python internals only (phase 4)

c8786fdf3d: section D runs the installed batch dispatch, batch merge and queue add on a repo-placement clone; each exits 2 naming fr placement move --to quiet, no gh call, judgements unchanged.

<!-- fr:journal kind=finding scope=plan id=p4-r11-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r11 -->
### p4-r11-resolved · finding [fixed] · resolves p4-r11: batch replace had no R30 placement gate (phase 4)

bd331f94b3: placement_gate.refuse_checkout; triage_batch_cmd stays line-neutral. ::test_replace_refuses_a_repo_the_engine_does_not_serve_before_any_session_call.

<!-- fr:journal kind=finding scope=plan id=p4-r12-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=p4-r12 -->
### p4-r12-resolved · finding [fixed] · resolves p4-r12: fr triage check advised a release workflow on pushes to fr-hold/** (phase 4)

5843e748cd rewords it. ::test_check_lists_a_repo_whose_queue_leaves_release_unstated.

<!-- fr:journal kind=finding scope=plan id=aa63cf9f34f7-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=aa63cf9f34f7 -->
### aa63cf9f34f7-resolved · finding [fixed] · resolves aa63cf9f34f7: scenario wave-queue-quiet-closeout fails: a second clone's merged feature root holds a spec stamped 3 while fr writes 4 (phase 4)

Fixed as p4-r3; whole scenario tier green.

<!-- fr:journal kind=finding scope=plan id=d1db4af1e115-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=d1db4af1e115 -->
### d1db4af1e115-resolved · finding [fixed] · resolves d1db4af1e115: scenario fr-branch-convert-real-copy fails: the gates it compares before and after the conversion differ for the cutover and fr-branch-layout runs ({} -> ops-post) (phase 4)

Fixed as p4-r4 (6215d04541).

<!-- fr:journal kind=finding scope=plan id=ef5d0948c529-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=ef5d0948c529 -->
### ef5d0948c529-resolved · finding [fixed] · resolves ef5d0948c529: fr acceptance check reports four rows whose level refs no longer resolve: fr-ops-deliver-section, fr-ops-devops-gate-hold, wave-queue-devops-barrier, queue-trust-label-adder-write (phase 4)

The reviewer re-judged it in scope (p4-r2): phases 1-3 removed the tests. Fixed by the amendments listed under p4-r2.

<!-- fr:journal kind=finding scope=plan id=326a7af8c86f-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=fixed resolves=326a7af8c86f -->
### 326a7af8c86f-resolved · finding [fixed] · resolves 326a7af8c86f: batch adopt cannot rename a branch under quiet or stealth, and R30 now leaves it no other placement (phase 4)

The reviewer re-judged it in scope (p4-r5): R30 is this run's. Fixed by 9240085ec0 and da9dab842d; the quiet rename design is ff11816e4b09.

<!-- fr:journal kind=finding scope=plan id=ff11816e4b09-resolved created=2026-12-16T20:29:08+00:00 phase=4 state=open resolves=ff11816e4b09 out_of_scope=true -->
### ff11816e4b09-resolved · finding [out-of-scope] · resolves ff11816e4b09: batch adopt cannot rename a branch under quiet or stealth: the quiet rename needs its own design (phase 4)

Not caused by this change: plan_rename refused a rename under quiet and stealth before this run (rename.py:128); a quiet rename needs its own design. Filed as a follow-up at deliver.

<!-- fr:journal kind=decision scope=plan id=p5-schema17-legacy created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-schema17-legacy · decision · Schema 17 reads an older file's removed entry kinds as `legacy` entries that keep the old kind in `was` (phase 5)

fr.triage.legacy.QueueRecordV16 (vocabularies inlined, sha-pinned) reads a file stamped 16 or lower; an entry of kind closeout, archive, export or housekeeping becomes {pr, kind: legacy, was: <kind>}. A legacy entry is never planned, built or landed, and states() shows it as `legacy`. An entry already in that form under an old stamp (a dump of the upgraded model, or a body written before its restamp) is recognised and left as it is; a `was` naming a kind that was not removed is refused. batch._rewrite re-dumps the queues block from the upgraded model when it writes any other section of an old file, so a file never carries a removed kind under stamp 17.

<!-- fr:journal kind=decision scope=plan id=p5-conflict-blocks-admission created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-conflict-blocks-admission · decision · A conflicting batch PR is no longer admitted: not conflicting is part of the one admission rule (R29) (phase 5)

Before, an approved batch PR that the forge read as CONFLICTING was still admitted and the queue met the conflict at build (R6). R29's one rule needs the PR not conflicting, so batch_readiness now returns `conflicting` for an approved PR too and the pass plans a conflict-probe (the existing hand-back path) instead. The board's card for such a PR reads `conflicting; the drive trial-merges it` instead of CONFLICT_HINT.

<!-- fr:journal kind=decision scope=plan id=p5-pending-is-ready created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-pending-is-ready · decision · In states(), pending checks and a run not yet delivered read `ready`; an ejected entry at an unmoved head reads red or conflicts (phase 5)

R31's closed set has no word for 'approved, checks still running' or 'not delivered', and neither holds the PR out for good, so both read `ready` (the readiness verdict still says why the queue has not built it). An entry the record ejected at its current head reads `red at <head>: <checks>` (checks from the eject's detail, else `its combination failed`) or `conflicts: <paths>`, and an entry the pass ejects now reads the eject's own state (`_leaving`), since it re-enters only once its head moves. The train id in `in train <id> slot <k>` is the combination's base, shortened to 12.

<!-- fr:journal kind=decision scope=plan id=p5-operator-red-need-now created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-operator-red-need-now · decision · An operator entry whose own head is red or conflicting is a Need at once, with no grace period (phase 5)

R32's grace period exists so a batch session can fix its own PR first (red_actions/RED_WAIT, unchanged for batches). An operator's PR has no session to hand back to, so wave_queue._operator_head_needs makes it one queue-need at once, naming the checks or the paths and `fr triage queue remove`; it leaves the Needs when the head moves to a green, clean one. `fr triage queue add` on such a PR adds it and prints a note with the same state. The conflict paths are named when a conflict was met at that head, else `paths unknown`.

<!-- fr:journal kind=decision scope=plan id=p5-collected-closeout-is-a-need created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-collected-closeout-is-a-need · decision · A collected close-out PR is a `closeout-needs-review` Need, never a queue entry (phase 5)

batch_drive._collected_step no longer approves or admits the collected close-out PR; once it would have, it returns a `closeout-needs-review` action (counted blocked) that says to review and merge it by hand or move the repo off the `repo` placement. Only a `repo`-placement repo can reach it, and R30 already holds those repos, so in practice the driver never gets there.

<!-- fr:journal kind=discovery scope=plan id=p5-unreachable-repo-closeout created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-unreachable-repo-closeout · discovery · The collected close-out session machinery stays as code no driver path reaches under R30 (phase 5)

Deleted: closeout_revive.py and its tests, the collected close-out approval read, the archive admission, the housekeeping read and the revived-PR snapshot fields. Kept, because removing them means removing the `repo` placement's close-out (phase 9's job): batch_closeout's collected close-out session start and marker handling, `fr triage batch closeout` under `repo`, the archive loop's non-admission parts, and batch_drive.collected_under_way (move_blockers.py imports it). R30's placement gate holds every `repo` repo, so none of it runs from the driver.

<!-- fr:journal kind=finding scope=plan id=p5-devops-skill-over-limit created=2026-12-16T21:40:04+00:00 phase=5 state=fixed review_scope=in -->
### p5-devops-skill-over-limit · finding [fixed] (reviewer: in scope) · fr-devops-gate's SKILL.md had grown to 122 lines in this run's phases 1-4, past the 120-line limit (phase 5)

test_skill_validation::test_under_120_lines[fr-devops-gate] failed on the branch (116 lines on main). Phase 5 joined two wrapped paragraphs to bring it to 120 lines, no wording changed, and re-synced the OpenCode and Hermes mirrors.

<!-- fr:journal kind=discovery scope=plan id=p5-scope-2054-2055 created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-scope-2054-2055 · discovery · #2054 is not in phase 5; #2055's lines were left alone (phase 5)

Phase 5 has no task for #2054 (as phases 3 and 4 did not). The wave driver's _one_feature, triage/drift.py and the `fr run advance` cursor-overwrite path (#2055, fixed on fix/run-name-followups) were not touched.

<!-- fr:journal kind=discovery scope=plan id=p5-fr-worktree-records-deleted created=2026-12-16T21:40:04+00:00 phase=5 -->
### p5-fr-worktree-records-deleted · discovery · The shared fr worktree has uncommitted deletions of other steps' record files that this phase did not make (phase 5)

At the end of phase 5, `git status` in the fr worktree shows the gates-and-queue implement/review records of phases 1-4 and two herdr-core-runner records deleted in the working tree while HEAD still holds them. No command of this phase deletes a record; this phase's fr writes were only `fr acceptance amend` and `set-status`, which commit by path. They are left for the orchestrator, which owns those records.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-12-16T21:40:04+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

The refactor was the deletion itself: closeout_revive.py, the housekeeping read, the archive admission and other_readiness/refused_others went, and Admitted/OtherEntry shrank to (repo, pr, at). What stayed (the collected close-out session machinery, reachable only under `repo`, which R30 holds) is phase 9's to remove with the placement.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-12-16T21:40:04+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

states() is one pure function that queue_view, queue_line, the board, `fr triage queue list` and the PR comment all read; EntryState and the comment's own state derivation were replaced, not wrapped, so nothing was left to clean.

<!-- fr:journal kind=discovery scope=plan id=p5-r5-repo-closeout-removed created=2026-12-16T23:11:26+00:00 phase=5 -->
### p5-r5-repo-closeout-removed · discovery · The collected close-out machinery that p5-unreachable-repo-closeout kept is removed (supersedes it) (phase 5)

Review p5-r5. p5-unreachable-repo-closeout said the collected close-out session code stays, reachable only under the repo placement. Commits e36b4c46b6 and e274e309f8 remove it: batch_drive's repo close-out planning, the Snapshot collected fields and closeout_waits; batch_closeout down to quiet_closeout and its hold texts; the collected methods of the wave driver mixins and ports; the verb fr triage batch closeout; the git seam helpers only it used (start_branch, run_fr, stale_artifacts, archive_moves, squash_all, changed_status, commits_since); ledger.closeout_read, ci_rerun.closeout_handed_back, wave_report.render_markdown and the git-policy posture. Kept: collected_under_way (move_blockers.py), the readers of old collected markers and events, the archive loop, closeout_hold (quiet), post_merge and its restart, the adoption of a merged hand PR. Every landed batch with no post-merge gate now closes out in process (closeout-fr). Acceptance rows exit-gates-collected-closeout and closeout-takeback-both-errors are retired; batch-closeout-after-merge, queue-closeout-due-at-landing and wave-queue-closeout-migrates are reworded; their levels re-pointed.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · states() showed every closed or cancelled PR the continuous record named as unapproved, forever (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · queue list and the board missed operator-added PRs not yet built (R31) (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · states() read ready for PRs admission refuses, and the PR comment said queued at position N (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · a conflicting batch PR never became a Need after a grace period (R32) (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r5 · finding [open] (reviewer: in scope) · the repo-placement close-out left unreachable by R30 had no later phase or issue removing it (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r6 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r6 · finding [open] (reviewer: in scope) · fr-wave-driver.md described removed queue entry kinds; queue list and states undocumented; stale comments (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r7 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r7 · finding [open] (reviewer: in scope) · change.yaml summary omitted fr triage queue list, the one-state line and the removed entry kinds (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r8 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r8 · finding [open] (reviewer: in scope) · queue-trains section E ran drive_pass in-process, never the installed CLI (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r9 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r9 · finding [open] (reviewer: in scope) · queue add paired head_oid with checks read by PR number, and an advisory read failure aborted the add (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r10 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r10 · finding [open] (reviewer: in scope) · states() was O(K*E) over a record that grows without bound (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r11 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r11 · finding [open] (reviewer: in scope) · _PARENS recovered check names from an eject's free-text detail (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=finding scope=plan id=p5-r12 created=2026-12-17T01:13:17+00:00 phase=5 state=open review_scope=in -->
### p5-r12 · finding [open] (reviewer: in scope) · fr-devops-gate SKILL.md met its line limit by joining lines to ~150 chars (phase 5)

Raised by the phase 5 reviewer; evidence in p5-review-1.

<!-- fr:journal kind=review scope=plan id=p5-review-1 created=2026-12-17T01:13:17+00:00 phase=5 -->
### p5-review-1 · review · phase 5 reviewed: twelve findings, all in scope, all fixed; seven regressions of earlier phases fixed alongside (phase 5)

Independent reviewer over spec R29/R31/R32, plan 05.yaml and 208df9b962^..c3f3dbe886. Judged sound: judgements schema 17 (frozen QueueRecordV16, 1-16 read, a released fr refuses 17), the deleted paths, decisions p5-conflict-blocks-admission and p5-operator-red-need-now, queue list read-only, the row moves. All twelve findings fixed. While fixing, the executor found unit tests broken by earlier phases of this run (judgements 17, journal 6, spec 4, ops gate help markup) and fixed five in 83a7833008 and e45466f272. Two more failures (test_repos_cmd.py:121, test_models_cmd.py:130) also fail at the merge-base 4a2ea23e1e: an xdist-on-macOS wrap of a long temp path in the printed output, not caused by this run. Fast tier: 1626 passed, 3176 left to CI.

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: states() showed every closed or cancelled PR the continuous record named as unapproved, forever (phase 5)

86731438c2: a closed/merged/cancelled PR leaves the state set. tests/unit/test_triage_queue_states.py::test_p5_r1_*.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: queue list and the board missed operator-added PRs not yet built (R31) (phase 5)

86731438c2: the list, the board and the driver line share one fold of the queue requests. test_triage_queue_cmd.py::test_list_prints_each_known_pr_with_its_one_state, ::test_p5_r2_the_board_and_the_driver_line_show_an_added_unbuilt_pr.

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: states() read ready for PRs admission refuses, and the PR comment said queued at position N (phase 5)

86731438c2: states come from the admission/readiness rule, with its reason and no position comment. test_triage_queue_states.py::test_p5_r3_* (incl. the release-1 base probe).

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: a conflicting batch PR never became a Need after a grace period (R32) (phase 5)

e341e6ca78: an own head red or conflicting gets OWN_HEAD_GRACE (30 min), then a red-pr or merge-conflict Need. tests/unit/test_own_head_grace.py.

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r5 -->
### p5-r5-resolved · finding [fixed] · resolves p5-r5: the repo-placement close-out left unreachable by R30 had no later phase or issue removing it (phase 5)

e36b4c46b6, e274e309f8, b327d372c3, a52259acbb, 1bddbf09e3 remove the collected close-out (incl. fr triage batch closeout), keeping collected_under_way, the quiet close-out, post_merge and the archive loop; budgets lowered. Rows amended (retired, reworded, re-pointed) in this feature's after-merge acceptance; discovery p5-r5-repo-closeout-removed supersedes p5-unreachable-repo-closeout. test_triage_quiet_closeout_drive.py; quiet_closeout scenario passes. 2bbe2a4ab2 removes the then-false 'post_merge failed, close-out held' line (test_triage_batch_drive_cmd.py::test_a_failing_post_merge_is_said_and_retried_every_pass).

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r6 -->
### p5-r6-resolved · finding [fixed] · resolves p5-r6: fr-wave-driver.md described removed queue entry kinds; queue list and states undocumented; stale comments (phase 5)

bc8082cb3f (page, covers += triage_queue_cmd.py, skill and mirrors, cli.md) and e36b4c46b6 (the four comments); fr docs check: 36 pages current.

<!-- fr:journal kind=finding scope=plan id=p5-r7-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r7 -->
### p5-r7-resolved · finding [fixed] · resolves p5-r7: change.yaml summary omitted fr triage queue list, the one-state line and the removed entry kinds (phase 5)

fr commit 528b94fc05 via fr change add --bump major.

<!-- fr:journal kind=finding scope=plan id=p5-r8-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r8 -->
### p5-r8-resolved · finding [fixed] · resolves p5-r8: queue-trains section E ran drive_pass in-process, never the installed CLI (phase 5)

3de6627989: section F runs the installed fr triage queue list and queue add against a fake gh, asserting the red and conflict notes, the list lines (incl. an operator-added unbuilt PR) and no gh write.

<!-- fr:journal kind=finding scope=plan id=p5-r9-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r9 -->
### p5-r9-resolved · finding [fixed] · resolves p5-r9: queue add paired head_oid with checks read by PR number, and an advisory read failure aborted the add (phase 5)

cdfbb6059e, 7a16c78861. test_p5_r9_a_failed_checks_read_is_named_and_the_add_proceeds, test_p5_r9_a_head_that_moved_during_the_read_names_no_state.

<!-- fr:journal kind=finding scope=plan id=p5-r10-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r10 -->
### p5-r10-resolved · finding [fixed] · resolves p5-r10: states() was O(K*E) over a record that grows without bound (phase 5)

86731438c2: one _index pass shared by states, _state_of and _operator_head_needs. test_p5_r10_*.

<!-- fr:journal kind=finding scope=plan id=p5-r11-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r11 -->
### p5-r11-resolved · finding [fixed] · resolves p5-r11: _PARENS recovered check names from an eject's free-text detail (phase 5)

86731438c2: QueueEjectEvent.checks (optional) is read first; _PARENS stays only as the old-event fallback. No schema bump: no released fr reads judgements 17. test_p5_r11_*.

<!-- fr:journal kind=finding scope=plan id=p5-r12-resolved created=2026-12-17T01:13:17+00:00 phase=5 state=fixed resolves=p5-r12 -->
### p5-r12-resolved · finding [fixed] · resolves p5-r12: fr-devops-gate SKILL.md met its line limit by joining lines to ~150 chars (phase 5)

df1feef655 shortens the wording to 120 lines; sync-opencode/hermes/readme --check in sync; skill-validation and neutrality tripwires pass.

<!-- fr:journal kind=decision scope=plan id=p6-forced-is-refused created=2026-12-17T01:36:32+00:00 phase=6 -->
### p6-forced-is-refused · decision · A force-push after the label leaves the approval refused, whatever the patch-id (phase 6)

With no ancestry to follow, a patch-id says the diff text is equal, not what else changed; this is wave-merge-queue R12 and l-security-r1. Spec R33 asks for a clean succession by patch-id, which a force-push cannot be. The approver labels again.

<!-- fr:journal kind=finding scope=plan id=p6-sec-forced-keeps-approval created=2026-12-17T01:36:32+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-forced-keeps-approval · finding [fixed] (reviewer: in scope) · first_head kept an approval across a force-push on patch-id equality alone (phase 6)

The first version recorded at the live head when a forced push followed the label and the patch-ids matched, against R12 and l-security-r1. Fixed, with a red test first (label at A, force-push to B with the same patch-id is unapproved).

<!-- fr:journal kind=decision scope=plan id=p6-refused-keeps-label created=2026-12-17T01:36:32+00:00 phase=6 -->
### p6-refused-keeps-label · decision · A refused first approval records nothing, keeps the label and reads unapproved with the reason (phase 6)

The cases the push record cannot order (fork, no record, an equal time, a record that does not end at the live head, an unreadable patch-id or succession) and a head that moved after the label without a clean succession all return Unlabelled(why). The label is not removed, so nothing is lost on a log lag; the reason is said once per head.

<!-- fr:journal kind=discovery scope=plan id=p6-activity-capture created=2026-12-17T01:36:32+00:00 phase=6 -->
### p6-activity-capture · discovery · The activity log was captured from PR 2078 (deleted head branch), with its pulls and timeline routes (phase 6)

The branch creation, four pushes and the deletion are the captured shape; the PR timeline's committed event for f149965 is dated before the ci:run label while the log shows it pushed after, which pins why the timeline does not serve (R33). Everything is derio-net's own public data.

<!-- fr:journal kind=discovery scope=plan id=p6-scope-2054-2055 created=2026-12-17T01:36:32+00:00 phase=6 -->
### p6-scope-2054-2055 · discovery · #2054 is not in phase 6's plan; the #2055 lines were left alone (phase 6)

The fr-queue/** push run folding the landing PR's own feature is not in phase 6; _one_feature, triage/drift.py and the fr run advance overwrite path were not touched.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t1 created=2026-12-17T01:36:32+00:00 phase=6 -->
### no-refactor-p6-t1 · discovery · no-refactor-because P6.T1 (phase 6)

see the record's refactor reason

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t2 created=2026-12-17T01:36:32+00:00 phase=6 -->
### no-refactor-p6-t2 · discovery · no-refactor-because P6.T2 (phase 6)

see the record's refactor reason

<!-- fr:journal kind=finding scope=plan id=p6-r1 created=2026-12-17T01:50:06+00:00 phase=6 state=open review_scope=in -->
### p6-r1 · finding [open] (reviewer: in scope) · head_changes paged the activity route by &page=n, which that cursor-paged endpoint ignores; no cap or repeat check, so a long log hung the driver in both clients (phase 6)

Raised by the phase 6 reviewer; evidence in p6-review-1.

<!-- fr:journal kind=finding scope=plan id=p6-r2 created=2026-12-17T01:50:06+00:00 phase=6 state=open review_scope=in -->
### p6-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md R33 insertion split the run-has-delivered definition and omitted the force-push and live-head rules (phase 6)

Raised by the phase 6 reviewer; evidence in p6-review-1.

<!-- fr:journal kind=finding scope=plan id=p6-r3 created=2026-12-17T01:50:06+00:00 phase=6 state=open review_scope=in -->
### p6-r3 · finding [open] (reviewer: in scope) · head_changes_of compared timestamps as strings (phase 6)

Raised by the phase 6 reviewer; evidence in p6-review-1.

<!-- fr:journal kind=finding scope=plan id=p6-r4 created=2026-12-17T01:50:06+00:00 phase=6 state=open review_scope=in -->
### p6-r4 · finding [open] (reviewer: in scope) · a permanent R33 refusal kept the label and named no remedy (phase 6)

Raised by the phase 6 reviewer; evidence in p6-review-1.

<!-- fr:journal kind=finding scope=plan id=p6-r5 created=2026-12-17T01:50:06+00:00 phase=6 state=open review_scope=out -->
### p6-r5 · finding [open] (reviewer: out of scope) · R33's push-time rule takes a push made seconds before the label as the labelled head even if the approver never saw it (phase 6)

Reviewer-tagged out of scope: a limit the spec's R33 accepts (the activity log orders pushes and the label by time only).

<!-- fr:journal kind=review scope=plan id=p6-review-1 created=2026-12-17T01:50:06+00:00 phase=6 -->
### p6-review-1 · review · phase 6 reviewed: four in-scope findings fixed, one out of scope (a spec design limit) (phase 6)

Independent reviewer over spec R33, plan 06.yaml and 7a2c25cca2..454bf4a737. Judged sound and fail-closed: the label adder's write check, the label time, every unreadable/forked/short/same-second/no-push/lagging-log/force-push/patch-id/succession case refuses; both GitHub clients share head_changes_of; fixtures are captured from derio-net/super-fr with only the operator's own identities; no schema shape change. Fixed p6-r1 (confirmed live: the activity endpoint ignores page and pages by cursor), p6-r2, p6-r3, p6-r4. Fast tier after the fixes: 1653 passed, 3254 left to CI.

<!-- fr:journal kind=finding scope=plan id=p6-r1-resolved created=2026-12-17T01:50:06+00:00 phase=6 state=fixed resolves=p6-r1 -->
### p6-r1-resolved · finding [fixed] · resolves p6-r1: head_changes paged the activity route by &page=n, which that cursor-paged endpoint ignores; no cap or repeat check, so a long log hung the driver in both clients (phase 6)

ab126c4aaa: follows the Link rel=next after cursor, ACTIVITY_PAGE_CAP 30, refuses on a repeated cursor or page. Confirmed live that page=2 returns page 1. tests/unit/test_real_ghrestclient.py::test_head_changes_follows_the_link_cursor_to_the_creation, ::test_a_log_that_ignores_the_cursor_ends_in_a_refusal_not_a_hang (captured per_page=2 pages with Link headers).

<!-- fr:journal kind=finding scope=plan id=p6-r2-resolved created=2026-12-17T01:50:06+00:00 phase=6 state=fixed resolves=p6-r2 -->
### p6-r2-resolved · finding [fixed] · resolves p6-r2: fr-wave-driver.md R33 insertion split the run-has-delivered definition and omitted the force-push and live-head rules (phase 6)

1bdf497cd7: the definition is whole again; the new paragraph names the live-head rule, force-push never counts, unreadable order shows unapproved, and the re-label remedy. fr docs check current.

<!-- fr:journal kind=finding scope=plan id=p6-r3-resolved created=2026-12-17T01:50:06+00:00 phase=6 state=fixed resolves=p6-r3 -->
### p6-r3-resolved · finding [fixed] · resolves p6-r3: head_changes_of compared timestamps as strings (phase 6)

ab126c4aaa: created_at and push times go through timestamps.parse_aware; an unparseable one refuses. test_the_creation_time_is_compared_as_a_time_not_as_text (+01:00 offset).

<!-- fr:journal kind=finding scope=plan id=p6-r4-resolved created=2026-12-17T01:50:06+00:00 phase=6 state=fixed resolves=p6-r4 -->
### p6-r4-resolved · finding [fixed] · resolves p6-r4: a permanent R33 refusal kept the label and named no remedy (phase 6)

ac4580e9c0: force-pushed, diff-changed and not-a-clean-succession refusals end with labelled_head.RELABEL (remove the approval label and add it again at the current head). Tests in tests/unit/test_triage_approval.py.

<!-- fr:journal kind=finding scope=plan id=p6-r5-resolved created=2026-12-17T01:50:06+00:00 phase=6 state=open resolves=p6-r5 out_of_scope=true -->
### p6-r5-resolved · finding [out-of-scope] · resolves p6-r5: R33's push-time rule takes a push made seconds before the label as the labelled head even if the approver never saw it (phase 6)

Not caused by this change's code: the spec's R33 orders pushes and the label by forge time, and accepts that a writer's push seconds before the label counts. Changing it is a design change to R33, not a defect of this implementation.

<!-- fr:journal kind=decision scope=plan id=0ac03608e912 created=2026-12-17T02:35:42+00:00 phase=7 -->
### 0ac03608e912 · decision · The four durable queue events carry what the executor decides on, not the plan's field list (phase 7)

queue_conflict (entry, head, paths, detail, onto), queue_trial (entry, head, target, paths), queue_wait (sha) and a fourth event, queue_merged (main), which replaces the executor's _merged_landings. The plan named slot/result/checks/since; those are not the keys the executor matches on (a trial is keyed by head and target, a wait by the combination sha), so the events carry those. The state of each entry is still derived by the existing fold (states()) over these events rather than stored. Slot leases are rebuilt with wave_queue.slot_leases over the record. fr.triage.queue_facts holds the readers (durable_conflicts, durable_trials, tried, check_waits, read_back_done).

<!-- fr:journal kind=decision scope=plan id=67208c2254a3 created=2026-12-17T02:35:42+00:00 phase=7 -->
### 67208c2254a3 · decision · The executor is built fresh every pass; only the trial-warning de-dupe stays on the driver (phase 7)

WaveDriver keeps no QueueExecutor across passes (_queue_execs is gone). The one in-memory thing left is which failed trial was already warned about (QueuePorts.warned, kept per repo on the driver): it decides nothing, only whether a line is said again. The trial port is on for every host driver, --single-pass included.

<!-- fr:journal kind=decision scope=plan id=a36c43b8cc1a created=2026-12-17T02:35:42+00:00 phase=7 -->
### a36c43b8cc1a · decision · The lease port is a check, read just before the landing; batch merge takes the host lease without a new line (phase 7)

QueuePorts.lease is lease.check_held (the local lease must be this runner's, and the state ref, fetched, must not carry another holder's). It is called inside land_push just before the atomic push and in land_merge before the first merge, so nothing of the landing is sent once another holder has the lease. LeaseLost propagates as a DriverRefusal (exit 2) naming the holder; any other read failure is a transient result ("nothing landed"). It checks rather than renews, because the pass already renewed at its start and a renewal here would race the new holder. take_lease now refuses a driver with no lease terms (cause lease:none) before the queue is read; _host_lease returns terms for a scope with no state repo too (local lease); build_driver fills the host lease when --yes and none was given, by editing its existing lease= line, so triage_batch_cmd.py stays at 2441 lines.

<!-- fr:journal kind=decision scope=plan id=67570eb66940 created=2026-12-17T02:35:42+00:00 phase=7 -->
### 67570eb66940 · decision · The equivalence and stop-after-step tests live in tests/integration/test_queue_resume.py (phase 7)

The plan put the fresh-vs-kept equivalence in tests/unit/test_queue_exec.py; it needs a real clone for builds, conflicts and trials, so it is test_an_executor_built_each_pass_decides_as_one_kept_alive beside the resume harness. test_queue_exec.py keeps the per-port unit tests (a trial once per head and target whichever process runs the pass; a wait recorded and expired over fresh executors).

<!-- fr:journal kind=discovery scope=plan id=b845d5752181 created=2026-12-17T02:35:42+00:00 phase=7 -->
### b845d5752181 · discovery · A queue record with no wave changes how the history and report pages pick a wave's queue report (phase 7)

Dropping QueueRecord.wave made every WaveReport wave None. The Batches page still keeps the newest per repo; the History page's finished-wave row and detail now pick the reports and CI cycles by the wave's member batch ids (history_waves._wave_row, history._wave_detail), and wave_report attributes a deferred batch to a record by time. An old record's wave label is dropped on read (legacy.upgrade_queues), so a History page of old records no longer says "wave N" in the report heading.

<!-- fr:journal kind=discovery scope=plan id=afce620c0a00 created=2026-12-17T02:35:42+00:00 phase=7 -->
### afce620c0a00 · discovery · Making --yes batch merge hold the drive lease needs its state directory in a repository (phase 7)

A scope whose state repo is set (collect mirrors it) and whose state sits in no git clone was already refused by the drive; batch merge is now refused the same way. tests/scenarios/batch-merge-skip-held.sh kept its state in a bare directory and now inits it as a repository with the state remote mapped to its bare origin.

<!-- fr:journal kind=discovery scope=plan id=8df33e2f7852 created=2026-12-17T02:35:42+00:00 phase=7 -->
### 8df33e2f7852 · discovery · The (phase 7)

Phase 7 changed nothing in the wave driver's _one_feature, packages/fr/src/fr/triage/drift.py or the fr run advance cursor path.

<!-- fr:journal kind=finding scope=plan id=6b9146505492 created=2026-12-17T02:35:42+00:00 phase=7 state=fixed review_scope=in -->
### 6b9146505492 · finding [fixed] (reviewer: in scope) · tests/integration/test_queue_land.py's kind-parametrised landing test failed since phase 5 removed the close-out, archive and housekeeping kinds (phase 7)

This run's phase 5 left the test parametrised over kinds that no longer exist; phase 7 narrowed it to the operator kind (commit 79238e8125).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t1 created=2026-12-17T02:35:42+00:00 phase=7 -->
### no-refactor-p7-t1 · discovery · no-refactor-because P7.T1 (phase 7)

refactored in place: the executor's in-memory facts were removed and their readers extracted to fr.triage.queue_facts; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t2 created=2026-12-17T02:35:42+00:00 phase=7 -->
### no-refactor-p7-t2 · discovery · no-refactor-because P7.T2 (phase 7)

the lease check is one helper (_lease_hold) shared by land_push and land_merge and one driver method; nothing duplicated to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t3 created=2026-12-17T02:35:42+00:00 phase=7 -->
### no-refactor-p7-t3 · discovery · no-refactor-because P7.T3 (phase 7)

T3 added a test and fixed no code: the resume paths already converged once T1 made every fact durable, so there was nothing to clean

<!-- fr:journal kind=discovery scope=plan id=ce13dd25c8ba created=2026-12-17T02:49:14+00:00 phase=7 -->
### ce13dd25c8ba · discovery · Phase 7 left the gh-2055 lines untouched (restates 8df33e2f7852, whose title was cut at a YAML comment) (phase 7)

Restates discovery 8df33e2f7852, whose title was truncated to "The" because the step record's title began "The #2055 ..." and YAML read " #" as the start of a comment. Its content, unchanged: phase 7 changed nothing in the wave driver's _one_feature, packages/fr/src/fr/triage/drift.py or the fr run advance cursor path (the lines another session fixes for gh#2055).

<!-- fr:journal kind=finding scope=plan id=p7-r1 created=2026-12-17T02:59:21+00:00 phase=7 state=open review_scope=in -->
### p7-r1 · finding [open] (reviewer: in scope) · batch merge --yes took and pushed the drive lease but never released it, leaving other drivers refused (phase 7)

Raised by the phase 7 reviewer; evidence in p7-review-1.

<!-- fr:journal kind=finding scope=plan id=p7-r2 created=2026-12-17T02:59:21+00:00 phase=7 state=open review_scope=in -->
### p7-r2 · finding [open] (reviewer: in scope) · the History wave detail rendered the whole continuous-queue report under every wave (phase 7)

Raised by the phase 7 reviewer; evidence in p7-review-1.

<!-- fr:journal kind=finding scope=plan id=p7-r3 created=2026-12-17T02:59:21+00:00 phase=7 state=open review_scope=in -->
### p7-r3 · finding [open] (reviewer: in scope) · wave_report._deferred_during attributed deferred batches by time only, not repo (phase 7)

Raised by the phase 7 reviewer; evidence in p7-review-1.

<!-- fr:journal kind=finding scope=plan id=p7-r4 created=2026-12-17T02:59:21+00:00 phase=7 state=open review_scope=in -->
### p7-r4 · finding [open] (reviewer: in scope) · WaveReport.wave was always None and its branches were dead (phase 7)

Raised by the phase 7 reviewer; evidence in p7-review-1.

<!-- fr:journal kind=finding scope=plan id=p7-r5 created=2026-12-17T02:59:21+00:00 phase=7 state=open review_scope=in -->
### p7-r5 · finding [open] (reviewer: in scope) · no test exercised WaveDriver.lease_check / DriverRefusal('lease:lost') end to end with a real state remote (phase 7)

Raised by the phase 7 reviewer; evidence in p7-review-1.

<!-- fr:journal kind=finding scope=plan id=p7-r6 created=2026-12-17T02:59:21+00:00 phase=7 state=open review_scope=in -->
### p7-r6 · finding [open] (reviewer: in scope) · plan journal discovery 8df33e2f7852 had a truncated title (phase 7)

Raised by the phase 7 reviewer; evidence in p7-review-1.

<!-- fr:journal kind=review scope=plan id=p7-review-1 created=2026-12-17T02:59:21+00:00 phase=7 -->
### p7-review-1 · review · phase 7 reviewed: six in-scope findings, all fixed (phase 7)

Independent reviewer over spec R34-R34b, plan 07.yaml and 1bdf497cd7..07c7a877b8. Judged sound: judgements stay at unreleased 17 with the four new events gated to 17 and 1-16 read through the frozen QueueRecordV16 (wave dropped on upgrade); no queue fact left in memory; read-back closes both crash windows; the lease is checked before every landing push and a lost/unreadable lease lands nothing; batch merge and a running driver cannot both land; the R34b test stops after each step and asserts single landings. All six findings fixed. Fast tier after the fixes: 1200 passed, 3898 left to CI; named scenarios pass.

<!-- fr:journal kind=finding scope=plan id=p7-r1-resolved created=2026-12-17T02:59:21+00:00 phase=7 state=fixed resolves=p7-r1 -->
### p7-r1-resolved · finding [fixed] · resolves p7-r1: batch merge --yes took and pushed the drive lease but never released it, leaving other drivers refused (phase 7)

47ed7c2d06: WaveDriver.releasing_lease() wraps the merge loop with the drive lock, releasing on finish, refusal and exception. tests/integration/test_queue_drive_cmd.py::test_batch_merge_releases_the_drive_lease_it_took_on_every_exit (finished/refused/raised, red before).

<!-- fr:journal kind=finding scope=plan id=p7-r2-resolved created=2026-12-17T02:59:21+00:00 phase=7 state=fixed resolves=p7-r2 -->
### p7-r2-resolved · finding [fixed] · resolves p7-r2: the History wave detail rendered the whole continuous-queue report under every wave (phase 7)

b76118b196: a wave's detail shows only its own PRs, headed '<repo>, wave N'. tests/unit/test_triage_history.py::test_a_waves_detail_shows_only_its_own_prs_of_a_record_two_waves_share.

<!-- fr:journal kind=finding scope=plan id=p7-r3-resolved created=2026-12-17T02:59:21+00:00 phase=7 state=fixed resolves=p7-r3 -->
### p7-r3-resolved · finding [fixed] · resolves p7-r3: wave_report._deferred_during attributed deferred batches by time only, not repo (phase 7)

b76118b196: a deferral counts only in a record of the batch's own repo. tests/unit/test_wave_queue_operator_view.py::test_a_deferral_in_another_repo_of_the_scope_is_not_in_this_repos_report.

<!-- fr:journal kind=finding scope=plan id=p7-r4-resolved created=2026-12-17T02:59:21+00:00 phase=7 state=fixed resolves=p7-r4 -->
### p7-r4-resolved · finding [fixed] · resolves p7-r4: WaveReport.wave was always None and its branches were dead (phase 7)

b76118b196: field and between-waves branches removed; the Batches page shows each repo's newest report without finished waves' PRs. test_triage_kanban_render.py::test_the_queue_section_keeps_the_newest_report_per_repo, ::test_a_finished_waves_prs_leave_the_report_the_batches_page_shows. Row batches-unfinished-only re-pointed by amendment (fr 322d8fd).

<!-- fr:journal kind=finding scope=plan id=p7-r5-resolved created=2026-12-17T02:59:21+00:00 phase=7 state=fixed resolves=p7-r5 -->
### p7-r5-resolved · finding [fixed] · resolves p7-r5: no test exercised WaveDriver.lease_check / DriverRefusal('lease:lost') end to end with a real state remote (phase 7)

5e4bdfb023: a real batch drive --once --yes over a bare state remote whose lease another host takes after renewal exits 2 naming the holder, main unmoved, no queue_land; with the lease port off the same test lands (mutation check). test_queue_drive_cmd.py::test_a_driver_whose_lease_is_taken_after_its_renewal_lands_nothing_and_stops_naming_the_holder; added to row queue-one-runner (fr 839168b).

<!-- fr:journal kind=finding scope=plan id=p7-r6-resolved created=2026-12-17T02:59:21+00:00 phase=7 state=fixed resolves=p7-r6 -->
### p7-r6-resolved · finding [fixed] · resolves p7-r6: plan journal discovery 8df33e2f7852 had a truncated title (phase 7)

fr ee58dc0b94: discovery ce13dd25c8ba restates it with a full title (the original was cut where YAML read ' #' as a comment).

<!-- fr:journal kind=decision scope=plan id=d-p8-schema17 created=2026-12-17T03:57:44+00:00 phase=8 -->
### d-p8-schema17 · decision · The train events and the halt's refused flag stay inside the unreleased judgements schema 17 (phase 8)

train_open, train_end and QueueHaltEvent.refused are new shapes in the judgements file. Every released fr writes 16 and reads up to 16, so none reads a 17 file; they are added to SCHEMA_17_EVENTS (and a refused halt below 17 is refused) instead of moving the schema again. A record with no train event reads its standing valid combinations as an implicit train, so a record written before trains lands as one.

<!-- fr:journal kind=decision scope=plan id=d-p8-retry-in-train created=2026-12-17T03:57:44+00:00 phase=8 -->
### d-p8-retry-in-train · decision · R13's fresh retry of a first red slot happens inside its train (phase 8)

A first red slot with fewer than two builds is rebuilt fresh inside the same train (slots after it with it). On the second red, the green prefix lands in one push, the red PR is handed back and the train ends; the slots after it join the next train, which the next pass closes on the landed tip.

<!-- fr:journal kind=decision scope=plan id=d-p8-waiting-fail-closed created=2026-12-17T03:57:44+00:00 phase=8 -->
### d-p8-waiting-fail-closed · decision · The waiting list fails closed on every read it depends on (phase 8)

A PR whose labels were not read (LivePr.labels None) waits with that reason. When the merged gated PRs cannot be read (Facts.gated_unread, a gated-prs truncation, a skipped repo, a PR with unread labels) no gated PR is admitted and the state says why. A gated PR with no wave (an operator's PR, or a batch with no wave) is not held back: it belongs to the wave whose gates are open (R36a). Unreadable repo settings read as no environment list, so every instance holds a final, the side that admits fewer gated PRs.

<!-- fr:journal kind=decision scope=plan id=d-p8-envs-no-list created=2026-12-17T03:57:44+00:00 phase=8 -->
### d-p8-envs-no-list · decision · With no environments list, a spec may name any environment and release status warns only when one is held (phase 8)

R36b says fr has no default and that until the list exists every instance holds a final. The brainstorm-resolve check (spec_policy_problems, fr.verification.spec_section.unlisted_envs) refuses an unlisted environment only once the repo lists some; with no list nothing is refused, so repos that use environments today keep working. fr release status adds its missing-list warning only when a waiting instance names an environment, so a repo without environments gets no new warning on every run.

<!-- fr:journal kind=decision scope=plan id=d-p8-settings-schema4 created=2026-12-17T03:57:44+00:00 phase=8 -->
### d-p8-settings-schema4 · decision · The environments list is settings schema 4; an older fr refuses a schema-4 file (phase 8)

Settings.environments is a list of {name, holds_final} (name by the instance grammar, at most ENV_MAX characters, each once; holds_final a strict bool), allowed only at schema 4. SCHEMAS is (1, 2, 3, 4). A released fr reads up to 3 and refuses a file stamped 4 as newer, which is the phase note: a repo that adds the list needs every host on this fr. The release status JSON gains `final` per waiting PR and a `closeout_only` list additively (schema 1 stays, as `held` did); release.py reads only `waiting`, from which a PR holding only close-out instances is left out.

<!-- fr:journal kind=discovery scope=plan id=x-p8-renamed-row-ref created=2026-12-17T03:57:44+00:00 phase=8 -->
### x-p8-renamed-row-ref · discovery · A merged wave-merge-queue row cited the slot-1-lands-alone test that trains removed (phase 8)

wave-queue-speculative-land (feature 2026-11-19-wave-merge-queue) cited test_a_green_first_slot_lands_alone_and_the_second_keeps_testing_on_the_landed_main, renamed in this phase because a green first slot now waits for its train. It is amended from this feature (set-status, same status ci) to cite test_wave_queue_trains.py#test_a_green_train_lands_in_one_push_and_ends_and_builds_nothing_more.

<!-- fr:journal kind=finding scope=plan id=f-p8-ops-writing-standard created=2026-12-17T03:57:44+00:00 phase=8 state=fixed review_scope=in -->
### f-p8-ops-writing-standard · finding [fixed] (reviewer: in scope) · docs/ops.md broke the ste writing standard after phase 3 of this run (phase 8)

scripts/check-writing-standards.sh failed on eight sentences of docs/ops.md over 25 words, all added by this run's phase 3 commits; main's copy passes. Split here, with the meaning kept; the check now exits 0.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t1 created=2026-12-17T03:57:44+00:00 phase=8 -->
### no-refactor-p8-t1 · discovery · no-refactor-because P8.T1 (phase 8)

the train state is two events and one replay field beside the existing combos; _plan_open was rewritten in the green step around _train_of and _decided, so no second pass was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t2 created=2026-12-17T03:57:44+00:00 phase=8 -->
### no-refactor-p8-t2 · discovery · no-refactor-because P8.T2 (phase 8)

the refused halt is one field threaded from LandResult to QueueHaltEvent and one guard in live_halt; nothing duplicated to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t3 created=2026-12-17T03:57:44+00:00 phase=8 -->
### no-refactor-p8-t3 · discovery · no-refactor-because P8.T3 (phase 8)

the waiting list is one function, wave_queue.waiting, read by _cands, states and cap_occupants; the merged-PR read went to its own module (fr.triage.gated_merged) in the green step to keep batch_drive under its budget

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t4 created=2026-12-17T03:57:44+00:00 phase=8 -->
### no-refactor-p8-t4 · discovery · no-refactor-because P8.T4 (phase 8)

holds_final is the one rule in fr.gates, read by the queue and release status; the settings field, the spec check and the init prompt are each a few lines with no repetition

<!-- fr:journal kind=decision scope=plan id=d-p8r1-envs-as-spec created=2026-12-17T04:18:12+00:00 phase=8 decided_by=agent -->
### d-p8r1-envs-as-spec · decision · Supersedes d-p8-envs-no-list: with no environments list every named environment is unlisted, and release status always says the list is missing (review p8-r1) (phase 8)

Supersedes d-p8-envs-no-list, which weakened R36b without amending the spec. The code now follows R36b as written: `unlisted_envs` treats a missing list as listing none, so a spec naming any environment is refused at the brainstorm and spec-review resolves and by `fr validate artifacts`, naming `fr settings init`; `fr release status` warns that the list is missing whenever the repo has none, whether or not anything waits; and `environments:` is the spec's mapping `<name>: {holds_final: <bool>}` (settings schema 4, unreleased, changed in place; names over the 29-character write limit read, up to 31, and `fr settings check` names them). This repo's own specs name no environments, so nothing of its own refuses.

<!-- fr:journal kind=finding scope=plan id=p8-r1 created=2026-12-17T04:32:05+00:00 phase=8 state=open review_scope=in -->
### p8-r1 · finding [open] (reviewer: in scope) · R36b's no-list refusal and release-status notice were weaker than the spec, and the environments shape was a list not the spec's mapping; only a journal decision recorded it (phase 8)

Raised by the phase 8 reviewer; evidence in p8-review-1.

<!-- fr:journal kind=finding scope=plan id=p8-r2 created=2026-12-17T04:32:05+00:00 phase=8 state=open review_scope=in -->
### p8-r2 · finding [open] (reviewer: in scope) · docs/tester-gate.md stated the brainstorm refusal and release-status notice unconditionally (phase 8)

Raised by the phase 8 reviewer; evidence in p8-review-1.

<!-- fr:journal kind=finding scope=plan id=p8-r3 created=2026-12-17T04:32:05+00:00 phase=8 state=open review_scope=in -->
### p8-r3 · finding [open] (reviewer: in scope) · fr settings init accepted duplicate environment names and wrote (under --quiet pushed) a file the model refuses, and asked before init_quiet's refusals (phase 8)

Raised by the phase 8 reviewer; evidence in p8-review-1.

<!-- fr:journal kind=finding scope=plan id=p8-r4 created=2026-12-17T04:32:05+00:00 phase=8 state=open review_scope=in -->
### p8-r4 · finding [open] (reviewer: in scope) · the board's drive_snapshot passed no final_envs, so it showed PRs waiting that the driver admits (phase 8)

Raised by the phase 8 reviewer; evidence in p8-review-1.

<!-- fr:journal kind=review scope=plan id=p8-review-1 created=2026-12-17T04:32:05+00:00 phase=8 -->
### p8-review-1 · review · phase 8 reviewed: four in-scope findings, all fixed (phase 8)

Independent reviewer over spec R35b, R35d, R36a, R36b, plan 08.yaml and 5e4bdfb023..76e4cf1f5a. Judged correct: train open/order/landing/train_end and rebuild on main moving; a refused push halts until retry; the waiting list fails closed in every unread case; settings schema 4 refused loudly by an older fr; judgements stay at unreleased 17 with the train events gated; release status fails closed on unreadable settings. Fixed p8-r1 (code now follows R36b as written), p8-r2, p8-r3, p8-r4, plus two readiness-queue tests phase 8 left red (df94dcc687). Fast tier after fixes: 1256 passed, 3 teardown errors caused by another session re-installing fr mid-run (the three pass alone), the rest left to CI; ten named scenarios pass.

<!-- fr:journal kind=finding scope=plan id=p8-r1-resolved created=2026-12-17T04:32:05+00:00 phase=8 state=fixed resolves=p8-r1 -->
### p8-r1-resolved · finding [fixed] · resolves p8-r1: R36b's no-list refusal and release-status notice were weaker than the spec, and the environments shape was a list not the spec's mapping; only a journal decision recorded it (phase 8)

5cea7cdccd: a missing list lists none, so a spec naming any environment is refused at brainstorm/spec-review and by fr validate artifacts; fr release status always says the list is missing; environments is the spec's mapping <name>: {holds_final}. Decision d-p8r1-envs-as-spec supersedes d-p8-envs-no-list. test_policy_off_spec::test_with_no_environment_list_a_spec_naming_any_environment_is_refused, test_release_status::test_with_no_environment_list_release_status_says_so_even_when_nothing_waits, test_settings_model::test_environments_are_a_mapping_at_schema_4_saying_whether_each_holds_a_final. No spec of this repo names an environment.

<!-- fr:journal kind=finding scope=plan id=p8-r2-resolved created=2026-12-17T04:32:05+00:00 phase=8 state=fixed resolves=p8-r2 -->
### p8-r2-resolved · finding [fixed] · resolves p8-r2: docs/tester-gate.md stated the brainstorm refusal and release-status notice unconditionally (phase 8)

36ae1946e0: tester-gate.md and fr-wave-driver.md say what the code does after p8-r1 (mapping, no-list refusal, the board's reading); fr docs check current, writing standards exit 0.

<!-- fr:journal kind=finding scope=plan id=p8-r3-resolved created=2026-12-17T04:32:05+00:00 phase=8 state=fixed resolves=p8-r3 -->
### p8-r3-resolved · finding [fixed] · resolves p8-r3: fr settings init accepted duplicate environment names and wrote (under --quiet pushed) a file the model refuses, and asked before init_quiet's refusals (phase 8)

607bb6bd0f, 6972414f7e: a repeated name is refused, the rendered file is read back with StrictLoader and the model before any write or push, and init_quiet asks only after its refusals. test_settings_cmd::test_init_quiet_refuses_a_name_answered_twice_and_pushes_nothing, ::test_init_quiet_refuses_an_existing_switch_before_asking, ::test_init_checks_the_rendered_file_itself_for_a_repeated_name.

<!-- fr:journal kind=finding scope=plan id=p8-r4-resolved created=2026-12-17T04:32:05+00:00 phase=8 state=fixed resolves=p8-r4 -->
### p8-r4-resolved · finding [fixed] · resolves p8-r4: the board's drive_snapshot passed no final_envs, so it showed PRs waiting that the driver admits (phase 8)

a80f2796e8: fr.triage.final_envs.read_final_envs is the one reader for driver and board; a repo whose list was not read says so on the waiting line. tests/unit/test_triage_board_envs.py::test_with_prod_holding_no_final_the_board_and_the_driver_both_admit_the_pr.

<!-- fr:journal kind=decision scope=plan id=d-p9-facts24 created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-facts24 · decision · The facts schema stays at 24 and judgements at 17, both unreleased (phase 9)

The train's release adds QueueSlotRelease to queue_built (judgements 17, gated by the validator) and changes no facts.json shape, so FACTS_SCHEMA stays at the unreleased 24 (R57).

<!-- fr:journal kind=decision scope=plan id=d-p9-compute-stays created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-compute-stays · decision · release.py keeps compute; only the commit check, notes and identity are shared (phase 9)

release.py's compute reads the forge and HEAD's version file, which R35a forbids the program. release_program.py holds the pieces both need (verify_staged, release_diff_problems, commit_body, BOT identity, ARTIFACT_TREES) and release.py imports them, so the two never disagree on what a release commit may change; the number comes from the tags in the program.

<!-- fr:journal kind=decision scope=plan id=d-p9-waiting-verdict created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-waiting-verdict · decision · The program reads the waiting verdict fr computed, not raw labels (phase 9)

fr.triage.queue_release.slot_facts runs fr.release_status over an in-memory forge of the PRs merged since the last final plus the slot's PRs, so the program applies R35a's rule to fr's own gate judgement; an unread label or an unknown read makes waiting null (an RC at most).

<!-- fr:journal kind=decision scope=plan id=d-p9-sandbox created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-sandbox · decision · The program runs credential-free on a throwaway repository; fr makes the commit (phase 9)

Security-relevant. The program runs from a git-less copy of main's tip (export_tracked), against a repository fr seeds for it (gitseam.seed_sandbox: git init with no template, the combination, tags and fr commit pushed in with --no-verify, checkout with hooks off), with mirror_env as its whole environment (no GH_TOKEN, no FR_*, empty HOME). fr never runs git in it again, reads back only the changed files (no symlink followed, no .git path, irregular files refused), copies them into its build worktree with take_generated and commits them on the combination with the message the program answers. Limit: no OS sandbox, the program keeps the user, filesystem and network. The release workflow's credential discipline (guard job, main-only release environment, which calls authenticate) is unchanged: phase 9 touches no workflow.

<!-- fr:journal kind=decision scope=plan id=d-p9-logged-prs created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-logged-prs · decision · The merged PRs are those the first-parent log of the default branch names since the last final (phase 9)

fr.triage.release_facts.logged_prs reads (#N) and Merge pull request #N on the first-parent line, as release.py's gh#1333 cross-check does, then pr_view for each PR's labels; a commit is never dropped by its author or subject.

<!-- fr:journal kind=decision scope=plan id=d-p9-stealth created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-stealth · decision · A train release is refused under stealth placement (phase 9)

release_inputs serves repo and quiet only: under stealth the fragments live on a tracking repo the release program cannot be handed by commit, so the driver says why and builds nothing rather than guess.

<!-- fr:journal kind=decision scope=plan id=d-p9-no-rc-final-tag created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-no-rc-final-tag · decision · No fragment and a final newest tag release nothing (phase 9)

R35a's rule as written: a final needs a pending fragment or an RC as the newest tag; an RC needs a waiting gate or unknown state and an installable change. With neither, the train lands with no release commit.

<!-- fr:journal kind=decision scope=plan id=d-p9-repo-fragments created=2026-12-17T05:16:58+00:00 phase=9 -->
### d-p9-repo-fragments · decision · Under repo placement a final still removes the consumed .changes fragments (phase 9)

Under quiet the fragments are on the fr branch and nothing is deleted; under repo the tree's own .changes/*.yaml are git rm'ed in the release commit, as release.py does today.

<!-- fr:journal kind=discovery scope=plan id=x-p9-no-2055 created=2026-12-17T05:16:58+00:00 phase=9 -->
### x-p9-no-2055 · discovery · Nothing of the #2055 boundary was touched (phase 9)

No change to the wave driver's _one_feature, fr/triage/drift.py or the fr run advance cursor path; the driver change is one QueuePorts field and its builder in wave_driver_queue.py.

<!-- fr:journal kind=finding scope=plan id=f-p9-sec-sandbox created=2026-12-17T05:16:58+00:00 phase=9 state=fixed review_scope=in -->
### f-p9-sec-sandbox · finding [fixed] (reviewer: in scope) · The release program ran against a worktree of the driver's clone (phase 9)

Security review p9 (HIGH): the program, or what a slot's PR put in its tree, could reach the driver's refs, config, hooks and the credentials its git calls use. Fixed in a9343cd2d2: throwaway repository, git-less program copy, fr takes the files back and commits. Test: test_queue_build.py::test_the_program_runs_in_a_sandbox_that_shares_no_git_dir_with_the_driver.

<!-- fr:journal kind=finding scope=plan id=f-p9-sec-logged-prs created=2026-12-17T05:16:58+00:00 phase=9 state=fixed review_scope=in -->
### f-p9-sec-logged-prs · finding [fixed] (reviewer: in scope) · Merged-PR facts dropped commits by author name or release-like subject (phase 9)

Security review p9 (MEDIUM): a PR landing authored like the release bot or titled like a release was hidden from release gating. This run copied the skip from release.py into release_facts; fixed in 22d48ace1d by reading every first-parent commit that names a PR. Test: tests/unit/test_release_facts.py.

<!-- fr:journal kind=finding scope=plan id=f-p9-release-py-skip created=2026-12-17T05:16:58+00:00 phase=9 state=open review_scope=out -->
### f-p9-release-py-skip · finding [open] (reviewer: out of scope) · release.py's logged_pr_dates still drops commits by author name or subject (phase 9)

scripts/release.py logged_pr_dates (the gh#1333 cross-check) skips a first-parent commit whose author is the bot or whose subject starts with the release prefix, and its test pins it. This run did not introduce it and does not reach that code (it only moved the constants into release_program.py). A PR landing named like the bot could hide from the cross-check there too; fix it the way release_facts now reads, or replace the reader when phase 10 moves the release workflow onto the train.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p9-t1 created=2026-12-17T05:16:58+00:00 phase=9 -->
### no-refactor-p9-t1 · discovery · no-refactor-because P9.T1 (phase 9)

The program was written new as a stdlib script, and the one refactor it called for, moving the shared commit check, notes, bot identity and artifact trees out of release.py into release_program.py, was part of making it green; nothing duplicated was left to clean.

<!-- fr:journal kind=finding scope=plan id=p9-r1 created=2026-12-17T05:52:27+00:00 phase=9 state=open review_scope=in -->
### p9-r1 · finding [open] (reviewer: in scope) · a slot built on an existing combination got release facts without the train members ahead of it, so a final could be cut while their gate waits (phase 9)

Raised by the phase 9 reviewer; evidence in p9-review-1.

<!-- fr:journal kind=finding scope=plan id=p9-r2 created=2026-12-17T05:52:27+00:00 phase=9 state=open review_scope=in -->
### p9-r2 · finding [open] (reviewer: in scope) · the sandbox checked the slot tree out with symlinks, and main's release program followed them outside the throwaway repo (phase 9)

Raised by the phase 9 reviewer; evidence in p9-review-1.

<!-- fr:journal kind=finding scope=plan id=p9-r3 created=2026-12-17T05:52:27+00:00 phase=9 state=open review_scope=in -->
### p9-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md misstated who reads the fragments and what an unread label does (phase 9)

Raised by the phase 9 reviewer; evidence in p9-review-1.

<!-- fr:journal kind=finding scope=plan id=p9-r4 created=2026-12-17T05:52:27+00:00 phase=9 state=open review_scope=in -->
### p9-r4 · finding [open] (reviewer: in scope) · release-in-train was unwired with no level ref (phase 9)

Raised by the phase 9 reviewer; evidence in p9-review-1.

<!-- fr:journal kind=finding scope=plan id=p9-r5 created=2026-12-17T05:52:27+00:00 phase=9 state=open review_scope=out -->
### p9-r5 · finding [open] (reviewer: out of scope) · release.py logged_pr_dates skips commits by author or subject, unchanged on origin/main (phase 9)

Reviewer-tagged out of scope: origin/main's scripts/release.py already has the skip (L774); this run only moved BOT_NAME and RELEASE_PREFIX into release_program.py. Same issue as f-p9-release-py-skip.

<!-- fr:journal kind=review scope=plan id=p9-review-1 created=2026-12-17T05:52:27+00:00 phase=9 -->
### p9-review-1 · review · phase 9 reviewed: four in-scope findings fixed, one out of scope (phase 9)

Independent reviewer over spec R35a, R56, plan 09.yaml and 36ae1946e0..092f4b8b61. Verified the two security fixes (program from main's git-less tip, credential-free env, fresh hook-less repo, take-back refusing links and unsafe paths, bounded time; release facts never drop a commit by author/subject), slot chaining, the one-commit landing shape, queue.release refusals, and the unchanged release.yml credential discipline. Fixed p9-r1 (facts missed members ahead, a fail-open final), p9-r2 (symlinks followed by the program), p9-r3, p9-r4. Out of scope: p9-r5 / f-p9-release-py-skip, by the operator's answer filed as a follow-up. Fast tier after the fixes: 1333 passed, 4001 left to CI.

<!-- fr:journal kind=finding scope=plan id=p9-r1-resolved created=2026-12-17T05:52:27+00:00 phase=9 state=fixed resolves=p9-r1 -->
### p9-r1-resolved · finding [fixed] · resolves p9-r1: a slot built on an existing combination got release facts without the train members ahead of it, so a final could be cut while their gate waits (phase 9)

3113b942a0: _build reads the PRs already in the base combination's chain from the queue record and passes them as build(ahead=...); an unreadable chain builds nothing. tests/integration/test_queue_land.py::test_a_slot_built_on_a_standing_combination_counts_the_members_ahead, ::test_a_red_slot_rebuilt_on_the_green_one_counts_the_members_ahead (both red before; now RC with prs=[1,2], waiting=[1]).

<!-- fr:journal kind=finding scope=plan id=p9-r2-resolved created=2026-12-17T05:52:27+00:00 phase=9 state=fixed resolves=p9-r2 -->
### p9-r2-resolved · finding [fixed] · resolves p9-r2: the sandbox checked the slot tree out with symlinks, and main's release program followed them outside the throwaway repo (phase 9)

f0b0b211ca: core.symlinks=false before checkout; a program change to a path that is a symlink in the slot stops the build naming it. tests/integration/test_queue_build.py::test_a_version_surface_the_slot_made_a_symlink_never_reaches_the_host.

<!-- fr:journal kind=finding scope=plan id=p9-r3-resolved created=2026-12-17T05:52:27+00:00 phase=9 state=fixed resolves=p9-r3 -->
### p9-r3-resolved · finding [fixed] · resolves p9-r3: fr-wave-driver.md misstated who reads the fragments and what an unread label does (phase 9)

8777702679: the page says the driver reads tags and first-parent PRs from git and PR records/labels from the forge, the program reads fragments from git, an unread PR or label gives an RC at most, and what stops a build. fr docs check current.

<!-- fr:journal kind=finding scope=plan id=p9-r4-resolved created=2026-12-17T05:52:27+00:00 phase=9 state=fixed resolves=p9-r4 -->
### p9-r4-resolved · finding [fixed] · resolves p9-r4: release-in-train was unwired with no level ref (phase 9)

fr cd425d479c..466cf2da31, c8cc90ccbc: 3 unit and 8 integration refs added; stays unwired with notes naming the half phase 9 built and what phase 10 owes.

<!-- fr:journal kind=finding scope=plan id=p9-r5-resolved created=2026-12-17T05:52:27+00:00 phase=9 state=open resolves=p9-r5 out_of_scope=true -->
### p9-r5-resolved · finding [out-of-scope] · resolves p9-r5: release.py logged_pr_dates skips commits by author or subject, unchanged on origin/main (phase 9)

Not caused by this change: origin/main's scripts/release.py logged_pr_dates already skips by author/subject (L774); this run only moved two constants and the train release path does not use it. The operator answered (question in this session) to file a follow-up issue, Part of #1934, at deliver.

<!-- fr:journal kind=finding scope=plan id=f-p9-release-py-skip-resolved created=2026-12-17T05:52:27+00:00 phase=9 state=open resolves=f-p9-release-py-skip out_of_scope=true answered_by=operator -->
### f-p9-release-py-skip-resolved · finding [out-of-scope] · resolves f-p9-release-py-skip: release.py's logged_pr_dates still drops commits by author name or subject (phase 9)

Not caused by this change: origin/main's scripts/release.py logged_pr_dates already skips by author/subject (L774); this run only moved two constants and the train release path does not use it. The operator answered (question in this session) to file a follow-up issue, Part of #1934, at deliver.

<!-- fr:journal kind=decision scope=plan id=d-p10-retest created=2026-12-17T06:37:24+00:00 phase=10 -->
### d-p10-retest · decision · R53: builds are counted per train, and the train end and the retest build carry the fault (phase 10)

A red slot that carried a release is built once more without it (QueueBuiltEvent.retest_of, retest_checks); green there ends the train with train_end.release_fault and checks after landing the slots before it, red hands the PR back. Two faults in a row write release_blocked; a block holds whatever the version until `fr triage queue release --retry`. These fields are shape changes inside judgements 17, which is unreleased, so no new stamp. An R53a rebuild loses that train's fault count (rare). The phase 9 test test_a_red_slot_rebuilt_on_the_green_one_counts_the_members_ahead became test_a_red_slot_is_tested_again_without_its_release_on_the_green_one, and the row ref moved with it.

<!-- fr:journal kind=decision scope=plan id=d-p10-release-train created=2026-12-17T06:37:24+00:00 phase=10 -->
### d-p10-release-train · decision · R52: a release-only train is a release_train event, landed as a queue_land with no entries (phase 10)

With no PR ready and no block, the pass emits queue-release-train; the executor asks the program and does nothing when no release is owed, so an idle pass reads the forge for the program's facts each pass. `--version X` is a release_retry with a version (the program refuses a taken number, one not above the last final, and a final a gate holds; an older program that ignores `version` is refused by the version check). The release train counts as driver work through QueuePlan.releasing, so batch_drive.py is untouched. _lease_before now uses release tips, fixing a phase 9 inconsistency.

<!-- fr:journal kind=decision scope=plan id=d-p10-r53a created=2026-12-17T06:37:24+00:00 phase=10 -->
### d-p10-r53a · decision · R53a compares kind, number and notes, the notes being the message without its fr-commit trailer (phase 10)

Just before the landing push the release is made again from the same inputs; a difference ends the train and builds it again. The fr-commit trailer moves with every fr write, so it is not part of the notes compared.

<!-- fr:journal kind=finding scope=plan id=f-p10-sec-planted-release created=2026-12-17T06:37:24+00:00 phase=10 state=fixed review_scope=in -->
### f-p10-sec-planted-release · finding [fixed] (reviewer: in scope) · security review (HIGH): a release-only train landed a sha read from the queue record after checking only its parent (phase 10)

The queue record is on the triage state branch, which anyone who can push it can write, so a planted release_train event could name any commit on main's tip and the driver would push it unreviewed. Fixed: release_changed makes the release again in the sandbox from the same inputs and raises ReleaseTamperedError when the recorded commit is not one commit on its combination or its tree differs from the one main's program makes now; the executor turns that into a named halt that lands nothing (tests: test_queue_trial.py::test_a_recorded_release_whose_tree_is_not_the_programs_is_refused, test_queue_exec.py::test_a_planted_release_halts_the_queue_and_lands_nothing). The tree comparison subsumes the version-surfaces-only diff check, since the program's own commit already passed verify_staged.

<!-- fr:journal kind=finding scope=plan id=f-p10-sec-release-without-program created=2026-12-17T06:37:24+00:00 phase=10 state=fixed review_scope=in -->
### f-p10-sec-release-without-program · finding [fixed] (reviewer: in scope) · security review (MEDIUM): a combination whose record carries a release landed it in a queue that makes no releases (phase 10)

Outside `queue.release: train` with `land: push` the release cannot be made again, so a recorded release commit was unverified. Fixed: _release_changed raises ReleaseTamperedError for any recorded release (release-only or a slot's) there, a halt that lands nothing (test_queue_exec.py::test_a_recorded_release_in_a_queue_that_makes_none_is_refused). The other paths that read a release sha from the record were checked: resume re-pushes a recorded combination only to its slot branch, never main, and _resume_landing/_resume_release only record a commit main already holds; every push to main goes through the queue-land branch, which runs the check.

<!-- fr:journal kind=decision scope=plan id=d-p10-workflow-train created=2026-12-17T06:37:24+00:00 phase=10 -->
### d-p10-workflow-train · decision · security: under train release.yml's check job holds the workflow token alone (phase 10)

A secretless `mode` job (contents read) reads queue.release from origin/fr-config:.fr/triage.yaml with pinned pyyaml and fails the run on a file it cannot read, so no path is guessed. The `check` job needs guard and mode, names no environment and no app key, and has contents/issues write and pull-requests read: it pushes only a tag (protect release tags refuses only update and deletion) and writes the issue and Release; fr's gate decision runs credential-free as in release.py. A planted fr-config switching to train only narrows the workflow to tagging a commit that passes every check; switching away runs today's guarded path. prepare and the suite are skipped under train; a version dispatch is refused by env, never interpolated.

<!-- fr:journal kind=decision scope=plan id=d-p10-check-rules created=2026-12-17T06:37:24+00:00 phase=10 -->
### d-p10-check-rules · decision · release_check.py: what follows from the recorded inputs, the notes and the owed test (phase 10)

The number follows when the last-final trailer is the newest final tag, the number is above it and no tag names it on another commit; a final also needs no holding gate now (release.waiting_prs). Notes are the release commit's body without its trailers, which the program wrote from the fragments at the fr commit. Owed means a commit since the newest tag changed an installable path and is older than queue.release_owed_hours; it can over-report while a gate holds a final. Only the tip is ever tagged, so an untagged older release commit of the same number is never tagged. version-sync runs `release_check.py queue-branch` on fr-queue/** pushes only, accepting a release commit as the last commit; change-fragment stays pull_request-only (pinned).

<!-- fr:journal kind=decision scope=plan id=d-p10-r35e created=2026-12-17T06:37:24+00:00 phase=10 -->
### d-p10-r35e · decision · R35e: setup-release-app.sh --train keeps require ci-ok with no bypass; release.py's refusal names no bypass (phase 10)

The mode is a flag, not read from fr-config, because the script runs from the operator's shell with gh only. Under --train the require step needs no app-pushed release, writes require ci-ok with no bypass actor (removing the app's), and names the identity that pushes a train: the driver host's gh credential with write access, admitted because a train's tip already carries ci-ok. docs/merge-protection.md corrects the statement that a required-checks rule refuses the driver's push.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p10-t1 created=2026-12-17T06:37:24+00:00 phase=10 -->
### no-refactor-p10-t1 · discovery · no-refactor-because P10.T1 (phase 10)

the release-only train's executor went into its own module (queue_release_exec.py) and push_landing was extracted from land_push as the work went green; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p10-t2 created=2026-12-17T06:37:24+00:00 phase=10 -->
### no-refactor-p10-t2 · discovery · no-refactor-because P10.T2 (phase 10)

release_check.py reuses release.py's tag, Release and gate-read code and release_program's commit check, so there was no duplicate to fold

<!-- fr:journal kind=finding scope=plan id=p10-r1 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r1 · finding [open] (reviewer: in scope) · an asked --version the program refuses kept the ask and blocked every PR train forever, with no Need and no cancel (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r2 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r2 · finding [open] (reviewer: in scope) · release.yml's schedule run skipped the check step (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r3 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r3 · finding [open] (reviewer: in scope) · release_check.judge did not derive the number from the recorded inputs (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r4 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r4 · finding [open] (reviewer: in scope) · setup-release-app.sh took the mode from a --train flag instead of fr-config (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r5 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r5 · finding [open] (reviewer: in scope) · release_check.owed timed the wait by commit date without --first-parent (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r6 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r6 · finding [open] (reviewer: in scope) · published release notes carried fr trailers and were found by subject (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r7 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r7 · finding [open] (reviewer: in scope) · an untagged landed release was owed again and every idle pass ran the program (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=finding scope=plan id=p10-r8 created=2026-12-17T07:12:49+00:00 phase=10 state=open review_scope=in -->
### p10-r8 · finding [open] (reviewer: in scope) · fr gate pass read queue.release from the cwd repo, not the PR's (phase 10)

Raised by the phase 10 reviewer; evidence in p10-review-1.

<!-- fr:journal kind=review scope=plan id=p10-review-1 created=2026-12-17T07:12:49+00:00 phase=10 -->
### p10-review-1 · review · phase 10 reviewed: eight in-scope findings, all fixed (phase 10)

Independent reviewer over spec R35e, R36, R51-R53c, plan 10.yaml and 8777702679..b87206da39. Verified the two security fixes (a recorded release lands only when main's program rebuilds the same tree on the leased base; a recorded release outside a train+push queue is refused) and release.yml's check job (workflow token only, no environment, no new trigger). Fixed all eight findings; release_refused and release_retry.cancel stay inside unreleased judgements 17. Fast tier after the fixes: 1650 passed, 3969 left to CI; queue_trains passes.

<!-- fr:journal kind=finding scope=plan id=p10-r1-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r1 -->
### p10-r1-resolved · finding [fixed] · resolves p10-r1: an asked --version the program refuses kept the ask and blocked every PR train forever, with no Need and no cancel (phase 10)

1bbc97aae2, 2ae010b19f: a durable release_refused event drops the ask, PR trains go on, one Need names it; fr triage queue release --cancel drops a pending or refused ask. test_wave_queue_trains.py::test_a_refused_asked_release_lets_pr_trains_go_on_and_one_need_names_it, ::test_cancel_drops_an_ask_and_its_refusal; test_queue_exec.py::test_an_asked_release_the_program_refuses_is_recorded_as_refused.

<!-- fr:journal kind=finding scope=plan id=p10-r2-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r2 -->
### p10-r2-resolved · finding [fixed] · resolves p10-r2: release.yml's schedule run skipped the check step (phase 10)

69030c6b3f, 5e7c920d38: check-and-tag runs on every event (workflow token only); owed runs after a refused check too. test_release_workflow.py::test_the_daily_run_checks_and_tags_the_tip_too.

<!-- fr:journal kind=finding scope=plan id=p10-r3-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r3 -->
### p10-r3-resolved · finding [fixed] · resolves p10-r3: release_check.judge did not derive the number from the recorded inputs (phase 10)

41b386dec3, 851ff0dfa3: expected_version runs release_program.decide over the recorded tags, fragments at fr-commit, waited: and asked: trailers; a mismatch is refused. test_release_check.py::test_a_tip_that_fails_a_check_is_not_tagged_and_kept_in_one_issue (v99.0.0 refused), ::test_a_candidate_whose_waited_trailer_says_none_is_not_the_programs.

<!-- fr:journal kind=finding scope=plan id=p10-r4-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r4 -->
### p10-r4-resolved · finding [fixed] · resolves p10-r4: setup-release-app.sh took the mode from a --train flag instead of fr-config (phase 10)

8374ecfb5f: reads queue.release from fr-config, refuses an unreadable value and a disagreeing flag before any write. test_setup_release_app.py::test_a_flag_that_disagrees_with_fr_config_refuses_and_writes_nothing, ::test_an_unreadable_queue_release_refuses.

<!-- fr:journal kind=finding scope=plan id=p10-r5-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r5 -->
### p10-r5-resolved · finding [fixed] · resolves p10-r5: release_check.owed timed the wait by commit date without --first-parent (phase 10)

e1fc064487: owed age counts from the landing on main's first parent. test_release_check.py::test_the_owed_age_is_counted_from_the_landing_on_main.

<!-- fr:journal kind=finding scope=plan id=p10-r6-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r6 -->
### p10-r6-resolved · finding [fixed] · resolves p10-r6: published release notes carried fr trailers and were found by subject (phase 10)

41b386dec3: notes come from the tag's own commit with every fr trailer stripped. test_release_check.py::test_the_published_notes_are_the_tags_commit_without_any_fr_trailer.

<!-- fr:journal kind=finding scope=plan id=p10-r7-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r7 -->
### p10-r7-resolved · finding [fixed] · resolves p10-r7: an untagged landed release was owed again and every idle pass ran the program (phase 10)

206c831ac3: queue_release_exec.waits_for_tag; an idle pass with a release waiting for its tag runs no program and builds no train. test_queue_trial.py::test_a_landed_release_waiting_for_its_tag_is_not_owed_again, test_queue_exec.py::test_an_idle_pass_with_a_release_waiting_for_its_tag_runs_no_program.

<!-- fr:journal kind=finding scope=plan id=p10-r8-resolved created=2026-12-17T07:12:49+00:00 phase=10 state=fixed resolves=p10-r8 -->
### p10-r8-resolved · finding [fixed] · resolves p10-r8: fr gate pass read queue.release from the cwd repo, not the PR's (phase 10)

6382d82463: target_release_mode reads it only from a checkout of the PR's repo, else says it cannot tell. test_gate_cmd.py::test_the_release_mode_is_read_only_from_a_checkout_of_the_prs_repo.

<!-- fr:journal kind=finding scope=plan id=ff11816e4b09-resolved-2 created=2026-12-17T07:13:13+00:00 phase=4 state=open resolves=ff11816e4b09 tracked_by=https://github.com/derio-net/super-fr/issues/2079 answered_by=operator -->
### ff11816e4b09-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2079] · resolves ff11816e4b09: batch adopt cannot rename a branch under quiet or stealth: the quiet rename needs its own design (phase 4)

Handed off by the operator as https://github.com/derio-net/super-fr/issues/2079.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md still listed `fr triage batch closeout`

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-triage SKILL.md described wave queues, drain, hold, defer/requeue/queue-retry and export entries

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-exit-gates.md said the queue keeps a release hold that fr release status names

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md and fr-devops-gate.md described a draining wave and a drain report with deferrals

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-devops-gate SKILL.md stage-7 row still said devops

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · shape file put the env-name limits in labels.py

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · release-time ops-pre pass verification was not bound to the merged head

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · release_facts docstring still said release-bot commits are skipped

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-security-r5 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-security-r5 · finding [open] (reviewer: in scope) · shape file called the release sandbox git-less and symlink-free

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · release_facts.release_inputs/release_run had no test

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · release_check.judge refusals untested

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · lease.check_held moved-ref branches untested

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · labelled_head.first_head refusals asserted only a non-empty reason

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · R29h refusals tested only on the engine function

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a failed ops-pre read became 'not verified' with the gate state known

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · an old tester hold with a 30-31 char env could not be passed and crashed the driver

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · release program exit 1 without JSON lost its stderr

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · stage 3 read an old gate:devops as ops-pre although the plan has no pre-merge op

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · the queue's waiting list dropped PRs held by ops-pre or a malformed label

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · queue_release_mode and the environments reader dropped why a read failed

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · _has_pre_op turned any doubt into pre_ops with no cause

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-17T08:17:30+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · earlier_open ignored case-variant and malformed ops-post holds

Raised by the lens review; evidence in lens-review-1.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-17T08:17:30+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · land_push lands queue-recorded combination commits checking only their parents, never their tree

Raised by the security lens. Base land_push on main (queue_exec.py at the merge-base) has the same parents-only check; phase 10's tree re-check covers release commits only. Limited by the required ci-ok and by write access already allowing a direct push.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-17T08:17:30+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy, errors, security, tests over the whole diff

Four reviewers, one per lens, over 4a2ea23e1e..HEAD and the shape file. 23 findings: 22 in scope, all fixed with tests (plus three automated security-scan follow-ups folded into l-security-r2 and l-errors-r7: second parents judged against main before the landing; no raw author or error text stored in a reason); l-security-r3 out of scope (pre-existing on main), filed at deliver. Fast tier after the fixes: 1632 passed, 4167 left to CI.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md still listed `fr triage batch closeout`

f7e5633912: page corrected; fr docs check current.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-triage SKILL.md described wave queues, drain, hold, defer/requeue/queue-retry and export entries

f7e5633912: rewritten for the one continuous queue; OpenCode and Hermes mirrors synced.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-exit-gates.md said the queue keeps a release hold that fr release status names

f7e5633912: says only release.py reads an older driver's hold.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md and fr-devops-gate.md described a draining wave and a drain report with deferrals

f7e5633912, 4301f69bb5: corrected.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-devops-gate SKILL.md stage-7 row still said devops

f7e5633912: ops-post; mirrors synced.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: shape file put the env-name limits in labels.py

Shape file corrected on the fr branch: ENV_MAX/ENV_READ_MAX are in gates.py.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: release-time ops-pre pass verification was not bound to the merged head

9112596af2, 3146f70a9c, 38823d3ef9: the marker head must be the merged head or followed by a clean succession whose merges bring in only main as it stood before the landing (landing_base); unreadable is unknown. tests/unit/test_ops_pre_pass.py, test_release_script.py::test_an_ops_pre_pass_is_bound_to_the_merged_head, test_ops_gate_cmd.py::test_stage_3s_succession_is_judged_against_main_before_the_landing.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: release_facts docstring still said release-bot commits are skipped

9112596af2: sentence removed.

<!-- fr:journal kind=finding scope=plan id=l-security-r5-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-security-r5 -->
### l-security-r5-resolved · finding [fixed] · resolves l-security-r5: shape file called the release sandbox git-less and symlink-free

Shape file corrected on the fr branch: a hook-less throwaway repo, links checked out as files, the program run from a git-less copy of main.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: release_facts.release_inputs/release_run had no test

9112596af2: test_release_facts.py covers pr_view failure, labels None, unknown reads, stealth refusal, HEAD_LIMIT, release_run.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: release_check.judge refusals untested

65451666cb: test_release_check.py covers merge-commit tip, waiting() raising, tag on another commit, no version.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: lease.check_held moved-ref branches untested

9aeaa260fb: test_triage_lease.py covers a moved ref still ours, released and unparsable.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: labelled_head.first_head refusals asserted only a non-empty reason

52b4ad9b2e: tests/unit/test_labelled_head.py names each reason, unreadable times included.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: R29h refusals tested only on the engine function

9577dfff95: test_ops_gap_quiet_fold.py::test_a_refused_ops_gap_check_stops_each_unit_at_stage_1; row ops-gap-pin-fails-closed re-pointed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a failed ops-pre read became 'not verified' with the gate state known

9112596af2, ff9af6ea01: OpsPreUnreadError/GateStateUnknownError make it unknown with sanitised text; test_release_status.py::test_an_ops_pre_pass_the_forge_cannot_verify_makes_the_gate_state_unknown.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: an old tester hold with a 30-31 char env could not be passed and crashed the driver

22e25c4f54: passes in its own spelling; a refused write is reported once, fails no pass. test_triage_drive_loose.py::test_a_gate_label_fr_may_not_write_is_reported_once_and_fails_no_pass.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: release program exit 1 without JSON lost its stderr

dd0a019c87, ff9af6ea01: sanitised stderr tail named. test_queue_exec.py::test_a_release_program_that_answers_no_json_names_its_stderr.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: stage 3 read an old gate:devops as ops-pre although the plan has no pre-merge op

ba9cf35f6a: old_pre=has_pre. test_ops_gate.py::test_stage_3_takes_an_old_devops_hold_as_ops_post_when_the_plan_has_no_pre_merge_op.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: the queue's waiting list dropped PRs held by ops-pre or a malformed label

c4289cf0a0: one predicate fr.labels.release_holds for release status, gated_merged and collect. test_wave_queue_trains.py::test_a_merged_pr_held_by_ops_pre_or_a_malformed_hold_holds_gated_prs.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: queue_release_mode and the environments reader dropped why a read failed

d72e207eb0: ModeUnknown(why) printed; reader keeps its sanitised error. test_triage_board_envs.py::test_an_unreadable_clone_keeps_its_error_in_the_environments_read.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: _has_pre_op turned any doubt into pre_ops with no cause

8f8928d611, ff9af6ea01: a fixed cause class carried to the board and driver, no raw names or exception text. test_gate_split.py::test_each_doubt_about_the_plan_carries_its_cause, tests/unit/test_reason_text_safety.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-17T08:17:30+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: earlier_open ignored case-variant and malformed ops-post holds

3fcfb446d4: read as unscoped ops-post, fail closed. test_ops_gate_units.py::test_an_earlier_malformed_or_case_variant_hold_holds_every_instance.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-17T08:17:30+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: land_push lands queue-recorded combination commits checking only their parents, never their tree

Not caused by this change: main's land_push already lands a recorded combination by its parents alone. Filed as a follow-up at deliver (Part of #1934).

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-12-17T08:35:49+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/2081 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2081] · resolves l-security-r3: land_push lands queue-recorded combination commits checking only their parents, never their tree

Filed at deliver as https://github.com/derio-net/super-fr/issues/2081.

<!-- fr:journal kind=finding scope=plan id=t8-b3 created=2026-12-17T10:12:13+00:00 state=fixed review_scope=in -->
### t8-b3 · finding [fixed] (reviewer: in scope) · closeout_due docstring still said the queue hold blocks a release

t8 review of 2080 (B3). Fixed 16ee980fc3.

<!-- fr:journal kind=finding scope=plan id=t8-b1 created=2026-12-17T10:12:34+00:00 state=fixed review_scope=in -->
### t8-b1 · finding [fixed] (reviewer: in scope) · the queue's waiting list counted every merged PR still holding a gate, however old

x

<!-- fr:journal kind=finding scope=plan id=t8-b1-resolved created=2026-12-17T10:13:03+00:00 state=fixed resolves=t8-b1 -->
### t8-b1-resolved · finding [fixed] · resolves t8-b1: the queue's waiting list counted every merged PR still holding a gate, however old

t8 review of PR 2080 (B1). Fixed f64ba4c78a, 5e9a7fd40a: the waiting list counts only PRs merged since the last final, in the driver and the board; spec R36a amended (fr d5192dd7fd). tests/unit/test_gated_window.py.

<!-- fr:journal kind=finding scope=plan id=t8-a3 created=2026-12-17T10:14:30+00:00 state=fixed review_scope=in -->
### t8-a3 · finding [fixed] (reviewer: in scope) · a first-parent subject merely starting with release: v read as a release commit

t8 review (A3). Fixed d7c15c17ee.

<!-- fr:journal kind=finding scope=plan id=t8-b2 created=2026-12-17T10:14:50+00:00 state=fixed review_scope=in -->
### t8-b2 · finding [fixed] (reviewer: in scope) · under a train release a red slot recorded before a stop was retested instead of ejected

t8 review (B2, R34b). Fixed ef986a5ce7: replay moves the slot parent and build count to the new main. Tests in test_wave_queue_trains.py and test_queue_resume.py.

<!-- fr:journal kind=finding scope=plan id=t8-a1 created=2026-12-17T10:15:13+00:00 state=fixed review_scope=in -->
### t8-a1 · finding [fixed] (reviewer: in scope) · a pre-merge op held its PR only through the gate:ops-pre label

t8 review (A1, R29a). Fixed dcc1c9e99c: readiness.plan_holds holds on pre_ops at the live head, and an unread plan fails closed. Spec amended in fr 0bb41d1d9c. Tests in test_triage_readiness_queue.py.

<!-- fr:journal kind=finding scope=plan id=t8-a2 created=2026-12-17T10:15:29+00:00 state=fixed review_scope=in -->
### t8-a2 · finding [fixed] (reviewer: in scope) · post-merge pass labels counted whoever added them

t8 review (A2). Fixed 3e82336180 and 5e9a7fd40a: only a write-access non-bot adder vouches a pass, in the release facts, release status, release.py and release_check, and the driver and board waiting list. Spec R36b amended in fr 0d51756cd4. Tests in test_release_facts.py, test_release_status.py, test_release_script.py and test_gated_window.py.

<!-- fr:journal kind=finding scope=plan id=t8-a4 created=2026-12-17T10:15:44+00:00 state=open review_scope=in -->
### t8-a4 · finding [open] (reviewer: in scope) · train release facts read merged PRs from first-parent subjects only, so a squash that lost its PR number is invisible to the gate verdict

t8 review (A4, unconfirmed). Not fixed here: under the rebase landing method every replayed commit names no PR, so a correct rule needs the landing method and a record of the queue landings, a design change.

<!-- fr:journal kind=finding scope=plan id=t8-a4-resolved created=2026-12-17T10:15:58+00:00 state=open resolves=t8-a4 tracked_by=derio-net/super-fr#2085 -->
### t8-a4-resolved · finding [deferred → derio-net/super-fr#2085] · resolves t8-a4: train release facts read merged PRs from first-parent subjects only, so a squash that lost its PR number is invisible to the gate verdict

A design change for another PR, as the reviewer asked; tracked by issue 2085, part of epic 1934.

<!-- fr:journal kind=finding scope=plan id=p6-r5-resolved-2 created=2026-12-17T10:55:59+00:00 phase=6 state=open resolves=p6-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2087 -->
### p6-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2087] · resolves p6-r5: R33's push-time rule takes a push made seconds before the label as the labelled head even if the approver never saw it (phase 6)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2087.

<!-- fr:journal kind=finding scope=plan id=f-p9-release-py-skip-resolved-2 created=2026-12-17T10:56:17+00:00 phase=9 state=open resolves=f-p9-release-py-skip tracked_by=https://github.com/derio-net/super-fr/issues/2088 -->
### f-p9-release-py-skip-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2088] · resolves f-p9-release-py-skip: release.py's logged_pr_dates still drops commits by author name or subject (phase 9)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2088.

<!-- fr:journal kind=finding scope=plan id=p9-r5-resolved-2 created=2026-12-17T10:56:32+00:00 state=open resolves=p9-r5 tracked_by=derio-net/super-fr#2088 -->
### p9-r5-resolved-2 · finding [deferred → derio-net/super-fr#2088] · resolves p9-r5: release.py logged_pr_dates skips commits by author or subject, unchanged on origin/main

The same release.py skip as f-p9-release-py-skip, filed once as issue 2088 on the operator's answer.

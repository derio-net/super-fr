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

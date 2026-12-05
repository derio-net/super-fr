<!-- fr:journal-schema=5 -->
# Journal: 2026-12-05-batch-gate-truth-2

<!-- fr:journal kind=repro scope=debug id=6916719fe87d created=2026-12-05T00:03:33+00:00 -->
### 6916719fe87d · repro · five gate-truth defects confirmed at origin/main b99813631

Read at origin/main b99813631; each defect is still present.

- #1869: commands/gate_cmd.py `_run_for` parses every cursor from `all_cursors` (archived included) with the live `parse_run_state` and refuses when one fails to parse, so one pre-v5 archived cursor refuses every run-less `fr gate pass`.
- #1880: `gate_cmd._refuse_on_blockers` does not catch `fr.ops.testplan.TestPlanInstanceError`, which `_gated_steps` raises through `check_step_instances`; `triage/ledger._blockers` catches it.
- #1885: `triage/ledger._blockers` and `gate_cmd._refuse_on_blockers` call `gate_blockers` with no `exclude_walks`/`exclude_outcomes`; only the DevOps stage (`ops/gate._owed_items`, `ops/placement.exclusions`) excludes what the pinned PR head carries.
- #1886: `journal/model.entries_at` returns [] on JournalParseError/OSError; `ops/holds._step_outcomes` (via `journal_entries`) and `ops/evidence.JournalEvidence` read through it, so a malformed journal reads as "no recorded outcome".
- #1833: `labels._gate_instances` skips a `gate:` label whose remainder fails `GateInstance.parse` (bare `continue`), so `held_gates`/`pre_merge_held` drop a malformed `gate:devops@<Env>`.

These are five separate causes with one theme (a gate surface that misreports or fails open), not one root cause.

<!-- fr:journal kind=decision scope=debug id=bb450147a7e4 created=2026-12-05T06:58:00+00:00 decided_by=operator -->
### bb450147a7e4 · decision · operator: fix #1869, #1880, #1886, #1833 here; #1885 leaves the batch

Asked at the batch's one-root-cause stop (five separate causes found). The operator chose to fix the four contained defects in this PR, each with its own failing test, and to take #1885 out: it needs a design (the driver's ledger read has no PR head, a squash merge leaves the head off main, and under quiet/stealth the excluded evidence is at an artifact pin) and gets its own fr-goal run. The PR body carries no Closes line for #1885.

<!-- fr:journal kind=decision scope=debug id=cc82f19e6f9d created=2026-12-05T06:59:49+00:00 -->
### cc82f19e6f9d · decision · #1833 supersedes tester-gate-walker R5's last sentence: a malformed gate label of a known gate holds

Spec 2026-11-29-tester-gate-walker R5 ends 'A label whose remainder does not parse as an instance is not a gate label, as today.' #1833 (that run's own lens finding l-errors-r10, filed by the operator) asks to warn or refuse instead, and the operator approved fixing it here. The change: a gate: label whose base (the text before '@' or '-passed') is a post-merge gate but whose remainder does not parse holds that base gate. held_gates and pre_merge_held fail closed, and a malformed '-passed' label never passes anything. labels.malformed_gate_labels names such labels, and the board's lane reason shows them. A gate: label naming no post-merge gate (gate:owner, gate:qa) stays not a gate label.

<!-- fr:journal kind=root-cause scope=debug id=48d9bd16b275 created=2026-12-05T07:18:25+00:00 -->
### 48d9bd16b275 · root-cause · four gate readers trusted an input they could not read, or read too much of it

#1869: gate_cmd._run_for parsed every cursor, archived included, with the live closed-world model before checking its branch. #1880: _refuse_on_blockers' exception set lagged the one triage/ledger._blockers grew (TestPlanInstanceError). #1886: entries_at reads leniently, and gate_items took its [] as 'nothing recorded'. #1833: labels._gate_instances dropped any gate: remainder GateInstance.parse refused, so held_gates and pre_merge_held failed open.

<!-- fr:journal kind=finding scope=debug id=fix-1869 created=2026-12-05T07:18:28+00:00 state=fixed -->
### fix-1869 · finding [fixed] · #1869 fixed: _run_for matches the raw branch key before the live model reads a cursor

Only a cursor naming the head ref is parsed; one naming it that the live model refuses, or one whose branch cannot be read, still refuses. Tests: test_ops_gate_pass.py#test_gh1869_an_archived_cursor_of_an_older_shape_does_not_block_a_run_less_pass (failed first with the reported extra_forbidden refusal), #test_gh1869_an_unreadable_cursor_naming_the_head_ref_still_refuses, #test_gh1869_a_cursor_whose_branch_cannot_be_read_still_refuses.

<!-- fr:journal kind=finding scope=debug id=fix-1880 created=2026-12-05T07:18:31+00:00 state=fixed -->
### fix-1880 · finding [fixed] · #1880 fixed: _refuse_on_blockers refuses on TestPlanInstanceError

Exit 2 naming the run and the step, as for TestPlanHeadingError. Test: test_ops_gate_pass.py#test_gh1880_a_step_naming_an_undeclared_environment_is_a_refusal_not_a_traceback (failed first: exit 1, a TestPlanInstanceError traceback).

<!-- fr:journal kind=finding scope=debug id=fix-1886 created=2026-12-05T07:18:34+00:00 state=fixed -->
### fix-1886 · finding [fixed] · #1886 fixed: gate_items says journal unreadable for an item whose journal does not parse

fr.journal.model.journal_read_problem probes the read-resolved journal strictly. gate_items uses it for the spec journal (steps without an outcome) and the plan journal (ops not closed). The item stays held, and the lenient readers and their other callers are unchanged. Tests: test_ops_holds_gate_items.py#test_gh1886_a_malformed_spec_journal_reads_unreadable_not_no_outcome, #test_gh1886_a_malformed_plan_journal_reads_unreadable_for_an_op, #test_gh1886_an_absent_journal_still_reads_as_no_outcome.

<!-- fr:journal kind=finding scope=debug id=fix-1833 created=2026-12-05T07:18:37+00:00 state=fixed -->
### fix-1833 · finding [fixed] · #1833 fixed: a malformed gate label of a post-merge gate holds its gate and is named

labels._gate_instances returns _GateLabels. A malformed hold adds its base gate to held_gates and pre_merge_held, and no pass releases it. A malformed -passed label passes nothing. labels.malformed_gate_labels lists them, and the board lanes (triage/lanes.malformed_note) name them. Tests: test_labels.py#test_gh1833_a_malformed_label_of_a_post_merge_gate_holds_its_gate, #test_gh1833_a_malformed_hold_is_released_by_no_pass, #test_a_gate_label_naming_no_post_merge_gate_is_not_a_gate_label, test_gate_instances_ledger.py#test_gh1833_the_lane_names_a_malformed_gate_label.

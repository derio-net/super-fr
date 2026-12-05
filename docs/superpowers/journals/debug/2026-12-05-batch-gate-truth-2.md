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

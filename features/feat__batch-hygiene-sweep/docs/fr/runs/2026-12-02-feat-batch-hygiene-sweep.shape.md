# Shape of the delivered change — hygiene-sweep

```
packages/fr/src/fr/
  journal/model.py          + entries_at(path)            lenient: missing / unparseable / OSError → []
                            + journal_entries(root,s,slug) = entries_at(resolve_journal_read_path(...))
  journal/__init__.py       + exports both
  plan_review/journal.py    - journal_entries              (imports it from fr.journal)
  record/gates.py           ~ import from fr.journal
  archive_followups.py      - _entries        → entries_at(path)   (path kept for OpenEnd / OwedEnd)
  ops/holds.py              - _journal_entries → journal_entries
  ops/evidence.py           - _entries        → entries_at(path)   (resolved, globbed, record_op)
  usage/compare.py, record/pr_body.py, triage/ledger.py   unchanged (fail closed)

  spec_table.py             ~ SPEC_TABLE_HEADER_RE, append_spec_row,
                              ensure_section_text, validate_spec_section   (were _private)
  plan_ops.py, plan_rework.py, migrate.py, repair.py      ~ public names

  utc_time.py                 parse_as_utc  ← the one naive-as-UTC reader (docstring lists its callers)
  run/telemetry.py          ~ parse_timestamp  = parse_as_utc(v) → .astimezone(UTC)
  triage/pacing_state.py    ~ _parsed          = parse_as_utc(v) or raise ValueError
  triage/quota.py           ~ budget_from_json = parse_as_utc(reset) → .astimezone(UTC)

  artifacts/trigger.py      - _SKIP_FALSY      → ci_truthy(environ, SKIP_ENV_VAR)
  triage/supervise.py       ~ _refuse: bare pass → _say("transient", board not rendered: …)
                            ~ _best_effort / _refuse: str(err) or type(err).__name__
  artifacts/commit.py       ~ _default_branch docstring: points at remote_default_ref
  commands/settings_cmd.py  ~ --quiet help: fr-config / .fr/settings.yaml (+ old copy on fr before 9.2)

tests/unit/
  test_journal_entries.py        + both readers; no private copy comes back (ast)
  test_spec_table_public.py      + no _name crosses out of spec_table (ast)
  test_run_durability.py         ~ guard + plan_review/*.py (glob), pinned against disk
  test_triage_timestamps.py      + fromisoformat & .replace(tzinfo=) scan; only parse_as_utc
  test_run_telemetry.py, test_triage_pacing_state.py, test_triage_quota.py   + R5 contracts
  test_migration_trigger.py      + FR_SKIP_MIGRATION truthy / falsy table
  test_triage_supervise.py       + board render failure reported (incl. empty message)

docs/
  explainers/01-fr-goal.md       ~ quiet switch = fr-config/.fr/settings.yaml (both passages, stop rule)
  triage/README.md               ~ export copies the durable set only; the state ref carries more
  (5 pages)                      ~ reviewed stamps
.changes/feat-batch-hygiene-sweep.yaml   + patch
```

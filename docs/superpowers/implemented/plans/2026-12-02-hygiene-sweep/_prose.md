# Hygiene sweep — implementation plan

One agentic phase (decision q3, fr-goal-light). Ten small findings, grouped by task:

1. **R1, R2 (#1727)** — `journal_entries` moves from `plan_review/journal.py` to `fr.journal`, catching
   `OSError` as the two lenient copies did; `archive_followups` and `ops/holds` lose their copies. The
   three fail-closed readers (`usage/compare`, `record/pr_body`, `triage/ledger`) stay as they are.
2. **R3 (#1732)** — the four `fr.spec_table` names other modules import become public.
3. **R4 (#1733)** — the plain-`write_text` guard globs `plan_review/*.py`.
4. **R5, R6 (#1725)** — three naive-as-UTC readers call `parse_as_utc`, keeping their contracts; a new
   AST scan fails any other function that pairs `fromisoformat` with `.replace(tzinfo=...)`.
5. **R7 (#1800)** — `FR_SKIP_MIGRATION` uses `ci_truthy`; `_SKIP_FALSY` goes.
6. **R8 (#1757)** — `Supervisor._refuse` says a failed board render as a `transient` line.
7. **R9–R11 (#1767, #1756, #1799)** — the quiet-placement explainer passage, the triage export
   sentence and `_default_branch`'s docstring match the code. #1795 needs no change (spec Background).

Every task is red → green; where a task has no separate refactor step, the cleanup is inside its
GREEN step (renames and deletions are the change itself).

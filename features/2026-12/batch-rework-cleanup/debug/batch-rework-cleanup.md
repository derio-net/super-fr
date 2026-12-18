<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-rework-cleanup--batch-rework-cleanup

<!-- fr:journal kind=hypothesis scope=debug id=scaffold-order created=2026-12-18T16:58:46+00:00 -->
### scaffold-order · hypothesis · A table refusal happens after rework consumes its number

rework_create writes the sibling before append_spec_row validates the section. A missing section should raise PlanEditError yet leave a sibling that the next number scan counts. Exercise that real refusal beside an existing rework, repair the spec and retry.

<!-- fr:journal kind=repro scope=debug id=orphan-repro created=2026-12-18T16:59:48+00:00 -->
### orphan-repro · repro · A refused second rework leaves its folder behind

Run uv run pytest --fr-ended --no-cov tests/unit/test_v2_plan_ops.py::test_rework_on_sectionless_spec_names_the_header_and_can_retry. Create rework 1, remove the spec table, then request the next rework. Before the fix the header error was correct, but the assertion that rework 2 did not exist failed.

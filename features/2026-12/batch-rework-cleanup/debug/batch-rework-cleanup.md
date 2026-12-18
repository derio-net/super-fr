<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-rework-cleanup--batch-rework-cleanup

<!-- fr:journal kind=hypothesis scope=debug id=scaffold-order created=2026-12-18T16:58:46+00:00 -->
### scaffold-order · hypothesis · A table refusal happens after rework consumes its number

rework_create writes the sibling before append_spec_row validates the section. A missing section should raise PlanEditError yet leave a sibling that the next number scan counts. Exercise that real refusal beside an existing rework, repair the spec and retry.

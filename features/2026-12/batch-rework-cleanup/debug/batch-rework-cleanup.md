<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-rework-cleanup--batch-rework-cleanup

<!-- fr:journal kind=hypothesis scope=debug id=scaffold-order created=2026-12-18T16:58:46+00:00 -->
### scaffold-order · hypothesis · A table refusal happens after rework consumes its number

rework_create writes the sibling before append_spec_row validates the section. A missing section should raise PlanEditError yet leave a sibling that the next number scan counts. Exercise that real refusal beside an existing rework, repair the spec and retry.

<!-- fr:journal kind=repro scope=debug id=orphan-repro created=2026-12-18T16:59:48+00:00 -->
### orphan-repro · repro · A refused second rework leaves its folder behind

Run uv run pytest --fr-ended --no-cov tests/unit/test_v2_plan_ops.py::test_rework_on_sectionless_spec_names_the_header_and_can_retry. Create rework 1, remove the spec table, then request the next rework. Before the fix the header error was correct, but the assertion that rework 2 did not exist failed.

<!-- fr:journal kind=root-cause scope=debug id=orphan-cause created=2026-12-18T17:00:01+00:00 -->
### orphan-cause · root-cause · The rework scaffold outlives a refused spec row

rework_create writes both plan files before append_spec_row validates the table. A PlanEditError exits without staging or undoing those files, so the next directory scan counts an unlisted plan.

<!-- fr:journal kind=finding scope=debug id=rework-rollback created=2026-12-18T17:02:46+00:00 state=fixed review_scope=in -->
### rework-rollback · finding [fixed] (reviewer: in scope) · Remove only the new rework scaffold when the spec refuses its row

On PlanEditError from append_spec_row, rework_create removes its two files and the new directory, then propagates the original refusal. The regression failed first on the orphan and now checks that the spec and an earlier rework's notes survive, and that fixing the table lets the next attempt create rework 2 exactly once. All 13 focused rework tests passed.

<!-- fr:journal kind=review scope=debug id=rework-review created=2026-12-18T17:06:48+00:00 -->
### rework-review · review · Independent review of the rework rollback

ReworkCheck returned no findings on the rework fix. The handler removes only the newly created scaffold and re-raises the refusal before staging. The regression checks preservation, cleanup, and retry with one row and the same number.

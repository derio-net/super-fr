<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-test-plan-headings--batch-test-plan-headings

<!-- fr:journal kind=hypothesis scope=debug id=lazy-heading created=2026-12-18T19:01:27+00:00 -->
### lazy-heading · hypothesis · The lazy continuation rule accepts a child heading as step content

The section scanner correctly keeps child sections. The item reader tests indentation and blank lines but does not recognize an unfenced child heading directly under a list item. Expect both step text and raw lines to include the heading and following prose.

<!-- fr:journal kind=repro scope=debug id=heading-repro created=2026-12-18T19:02:12+00:00 -->
### heading-repro · repro · Four heading levels leak into the preceding step

uv run pytest --fr-ended -q --no-cov tests/unit/test_closeout_outcome.py -k "child_heading or heading_like": 4 failed, 2 passed. Expected Run it twice.; received Run it twice. ### Checks Notes for the next check. Fence and prose controls passed.

<!-- fr:journal kind=root-cause scope=debug id=heading-cause created=2026-12-18T19:02:26+00:00 -->
### heading-cause · root-cause · A nonblank preceding line is enough to continue an item across a heading

test_plan_steps appends every adjacent non-item line to both text and raw without checking for an unfenced child heading. End the item there, not the section, so later items remain numbered in sequence.

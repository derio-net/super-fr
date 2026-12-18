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

<!-- fr:journal kind=finding scope=debug id=child-heading created=2026-12-18T19:04:56+00:00 state=fixed -->
### child-heading · finding [fixed] · Keep child headings out of Test Plan steps

Four regression cases failed at c3122ca12b before the fix. At de617ec1a3, an unindented level 3–6 heading outside a fence ends the current item, so neither the heading nor its prose enters the step text or raw lines. Later steps retain their numbering and tags. The parser and caller tests passed (485 passed, 1 skipped), including continuations, fences and prose-only plans.

<!-- fr:journal kind=review scope=debug id=heading-review created=2026-12-18T19:09:11+00:00 -->
### heading-review · review · Review of Test Plan heading boundaries

HeadingReview reviewed the parser and regression tests and raised one in-scope finding, d-r1.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-18T19:09:11+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Preserve heading lines inside fenced examples containing a different fence delimiter.

A triple-backtick example within a tilde fence was mistaken for a close, truncating both text and raw lines at the example heading.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-18T19:09:11+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Preserve heading lines inside fenced examples containing a different fence delimiter.

Reproduced both different-character and shorter-run cases in test_child_heading_inside_a_fenced_example_stays_in_the_step. Commit 9a882e78d7 tracks the opening run across heading, section and item scans and closes it only with a bare run of the same character at least as long. Parser and caller tests passed (487 passed, 1 skipped), as did Ruff and docs check.

<!-- fr:journal kind=finding scope=debug id=inline-spans created=2026-12-18T19:12:14+00:00 state=fixed -->
### inline-spans · finding [fixed] · Keep the next tagged step visible after inline backtick spans

The mixed-fence fix initially mistook inline triple-backtick spans for open fences. The coordinator supplied an example in which only one of two steps survived. The new regression failed before a916635a27 and passed after the parser rejected backticks in a backtick opener’s info string. All nine boundary cases passed, and the coordinator independently rechecked the example.

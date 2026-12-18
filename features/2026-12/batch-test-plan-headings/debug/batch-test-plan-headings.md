<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-test-plan-headings--batch-test-plan-headings

<!-- fr:journal kind=hypothesis scope=debug id=lazy-heading created=2026-12-18T19:01:27+00:00 -->
### lazy-heading · hypothesis · The lazy continuation rule accepts a child heading as step content

The section scanner correctly keeps child sections. The item reader tests indentation and blank lines but does not recognize an unfenced child heading directly under a list item. Expect both step text and raw lines to include the heading and following prose.

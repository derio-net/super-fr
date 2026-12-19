<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-report-links--quiet-report-links

<!-- fr:journal kind=repro scope=debug id=report-links created=2026-12-19T16:49:36+00:00 -->
### report-links · repro · Quiet reports send moved artifacts to the product ref (#2116)

Reported for detached CI: render acceptance report with --link-mode github using a matrix with spec, journal and code references after a quiet move. The report succeeds but the product tree no longer contains the spec or journal. Check both HTML and Markdown destinations against synthetic git trees.

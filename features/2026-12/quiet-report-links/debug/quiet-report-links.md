<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-report-links--quiet-report-links

<!-- fr:journal kind=repro scope=debug id=report-links created=2026-12-19T16:49:36+00:00 -->
### report-links · repro · Quiet reports send moved artifacts to the product ref (#2116)

Reported for detached CI: render acceptance report with --link-mode github using a matrix with spec, journal and code references after a quiet move. The report succeeds but the product tree no longer contains the spec or journal. Check both HTML and Markdown destinations against synthetic git trees.

<!-- fr:journal kind=root-cause scope=debug id=product-only created=2026-12-19T16:50:00+00:00 -->
### product-only · root-cause · Both report formats discard the placement before linking

Logical.path_view returns repo-shaped IDs so checkers can compare refs. LinkBuilder treats those IDs and historic path refs as product files and selects the requested product ref for every own-repo URL. Archive probing below the product checkout cannot locate the moved files. Resolve these paths through the reader layout, retaining the product and sibling paths for code.

<!-- fr:journal kind=finding scope=debug id=current-links created=2026-12-19T16:54:05+00:00 state=fixed -->
### current-links · finding [fixed] · Resolve moved artifacts before building GitHub URLs

The mixed-reference regression in test_acceptance_report_quiet.py expects both formats to address the actual product, sibling and fr trees, including anchors and a plan directory. The old builder sent every own link to the product. LinkBuilder now uses the same reader layout as the logical view, following former IDs, paths, the old root and archived names. Ruff and 143 focused tests passed in isolation.
